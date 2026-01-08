"""
Аналитические эндпоинты для расчёта транспортных метрик.

Реализованные показатели:
- γ (gamma) — коэффициент использования грузоподъёмности
- Tц — время цикла рейса (интервал между последовательными рейсами)
- Псм — производительность за смену (тонны и рейсы)
- Тепловая карта активности (час × день недели)
- Сравнение смен
- Анализ маршрутов
- Рейтинг эффективности водителей
- Грузопотоки (Sankey)
"""

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case, literal, or_
from sqlalchemy.sql import text
from datetime import date, timedelta
from decimal import Decimal
from collections import defaultdict
import statistics

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Trip, Driver, Vehicle, Location, CargoType

router = APIRouter()


# ============================================================================
# γ (Gamma) — Коэффициент использования грузоподъёмности
# ============================================================================

@router.get("/load-factor")
async def get_load_factor_analysis(
    start_date: date,
    end_date: date,
    group_by: str = Query("vehicle", enum=["vehicle", "driver", "date"]),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Анализ коэффициента загрузки γ = qф / qн.

    где qф — фактическая масса груза (net_weight),
        qн — номинальная грузоподъёмность (max_load).

    Щебень — груз I класса, норматив γ = 0.85–0.95.

    ВАЖНО: qн определена как P95 (95-й перцентиль) фактических перевозок,
    т.к. в исходных данных отсутствуют паспортные характеристики ТС.

    Границы (с учётом P95 как max_load):
    - γ < 0.70 — критический недогруз
    - γ 0.70–0.85 — недогруз
    - γ 0.85–0.95 — оптимально (норма I класса)
    - γ 0.95–1.00 — повышенная загрузка
    - γ > 1.00 — выше P95 (верхние 5% рейсов, не обязательно перегруз)

    Группировка:
    - vehicle: по ТС (сравнение эффективности использования машин)
    - driver: по водителям (сравнение стиля загрузки)
    - date: динамика по дням
    """

    # Базовые расчёты γ для каждого рейса (только где есть max_load)
    base_query = (
        select(
            Trip.id,
            Trip.trip_timestamp,
            Trip.driver_id,
            Trip.vehicle_id,
            Trip.net_weight,
            Vehicle.max_load,
            (Trip.net_weight / Vehicle.max_load).label("gamma"),
        )
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Vehicle.max_load > 0,
            Vehicle.max_load.isnot(None),
        )
    )

    if group_by == "vehicle":
        query = (
            select(
                Vehicle.id.label("entity_id"),
                Vehicle.reg_number.label("name"),
                Vehicle.vehicle_class,
                Vehicle.max_load,
                func.count(Trip.id).label("trips_count"),
                func.avg(Trip.net_weight / Vehicle.max_load).label("avg_gamma"),
                func.min(Trip.net_weight / Vehicle.max_load).label("min_gamma"),
                func.max(Trip.net_weight / Vehicle.max_load).label("max_gamma"),
                func.stddev(Trip.net_weight / Vehicle.max_load).label("std_gamma"),
                # Количество рейсов в норме (0.85-0.95, норма I класса)
                func.sum(
                    case(
                        ((Trip.net_weight / Vehicle.max_load).between(0.85, 0.95), 1),
                        else_=0
                    )
                ).label("in_norm_count"),
                # Недогрузы (< 0.85)
                func.sum(
                    case(
                        (Trip.net_weight / Vehicle.max_load < 0.85, 1),
                        else_=0
                    )
                ).label("underload_count"),
                # Выше нормы (> 0.95)
                func.sum(
                    case(
                        (Trip.net_weight / Vehicle.max_load > 0.95, 1),
                        else_=0
                    )
                ).label("overload_count"),
            )
            .join(Vehicle, Trip.vehicle_id == Vehicle.id)
            .where(
                func.date(Trip.trip_timestamp) >= start_date,
                func.date(Trip.trip_timestamp) <= end_date,
                Vehicle.max_load > 0,
                Vehicle.max_load.isnot(None),
            )
            .group_by(Vehicle.id, Vehicle.reg_number, Vehicle.vehicle_class, Vehicle.max_load)
            .order_by(func.avg(Trip.net_weight / Vehicle.max_load).desc())
        )

        result = await db.execute(query)
        rows = result.all()

        items = []
        for row in rows:
            trips_count = row.trips_count or 1
            items.append({
                "entity_id": row.entity_id,
                "name": row.name,
                "vehicle_class": row.vehicle_class,
                "max_load": float(row.max_load) if row.max_load else None,
                "trips_count": row.trips_count,
                "avg_gamma": round(float(row.avg_gamma), 3) if row.avg_gamma else None,
                "min_gamma": round(float(row.min_gamma), 3) if row.min_gamma else None,
                "max_gamma": round(float(row.max_gamma), 3) if row.max_gamma else None,
                "std_gamma": round(float(row.std_gamma), 3) if row.std_gamma else None,
                "in_norm_pct": round(row.in_norm_count / trips_count * 100, 1),
                "underload_pct": round(row.underload_count / trips_count * 100, 1),
                "overload_pct": round(row.overload_count / trips_count * 100, 1),
                "status": _gamma_status(float(row.avg_gamma) if row.avg_gamma else 0),
            })

    elif group_by == "driver":
        query = (
            select(
                Driver.id.label("entity_id"),
                Driver.full_name.label("name"),
                func.count(Trip.id).label("trips_count"),
                func.avg(Trip.net_weight / Vehicle.max_load).label("avg_gamma"),
                func.min(Trip.net_weight / Vehicle.max_load).label("min_gamma"),
                func.max(Trip.net_weight / Vehicle.max_load).label("max_gamma"),
                func.sum(
                    case(
                        ((Trip.net_weight / Vehicle.max_load).between(0.85, 0.95), 1),
                        else_=0
                    )
                ).label("in_norm_count"),
            )
            .join(Vehicle, Trip.vehicle_id == Vehicle.id)
            .join(Driver, Trip.driver_id == Driver.id)
            .where(
                func.date(Trip.trip_timestamp) >= start_date,
                func.date(Trip.trip_timestamp) <= end_date,
                Vehicle.max_load > 0,
                Vehicle.max_load.isnot(None),
            )
            .group_by(Driver.id, Driver.full_name)
            .order_by(func.avg(Trip.net_weight / Vehicle.max_load).desc())
        )

        result = await db.execute(query)
        rows = result.all()

        items = []
        for row in rows:
            trips_count = row.trips_count or 1
            items.append({
                "entity_id": row.entity_id,
                "name": row.name,
                "trips_count": row.trips_count,
                "avg_gamma": round(float(row.avg_gamma), 3) if row.avg_gamma else None,
                "min_gamma": round(float(row.min_gamma), 3) if row.min_gamma else None,
                "max_gamma": round(float(row.max_gamma), 3) if row.max_gamma else None,
                "in_norm_pct": round(row.in_norm_count / trips_count * 100, 1),
                "status": _gamma_status(float(row.avg_gamma) if row.avg_gamma else 0),
            })

    else:  # date
        query = (
            select(
                func.date(Trip.trip_timestamp).label("date"),
                func.count(Trip.id).label("trips_count"),
                func.avg(Trip.net_weight / Vehicle.max_load).label("avg_gamma"),
                func.min(Trip.net_weight / Vehicle.max_load).label("min_gamma"),
                func.max(Trip.net_weight / Vehicle.max_load).label("max_gamma"),
            )
            .join(Vehicle, Trip.vehicle_id == Vehicle.id)
            .where(
                func.date(Trip.trip_timestamp) >= start_date,
                func.date(Trip.trip_timestamp) <= end_date,
                Vehicle.max_load > 0,
                Vehicle.max_load.isnot(None),
            )
            .group_by(func.date(Trip.trip_timestamp))
            .order_by(func.date(Trip.trip_timestamp))
        )

        result = await db.execute(query)
        rows = result.all()

        items = [
            {
                "date": row.date.isoformat(),
                "trips_count": row.trips_count,
                "avg_gamma": round(float(row.avg_gamma), 3) if row.avg_gamma else None,
                "min_gamma": round(float(row.min_gamma), 3) if row.min_gamma else None,
                "max_gamma": round(float(row.max_gamma), 3) if row.max_gamma else None,
            }
            for row in rows
        ]

    # Общая статистика с разбивкой по зонам
    gamma_expr = Trip.net_weight / Vehicle.max_load
    overall_query = (
        select(
            func.count(Trip.id).label("total_trips"),
            func.avg(gamma_expr).label("overall_avg_gamma"),
            # Разбивка по зонам
            func.sum(case((gamma_expr < 0.70, 1), else_=0)).label("critical_underload"),
            func.sum(case((gamma_expr.between(0.70, 0.8499), 1), else_=0)).label("underload"),
            func.sum(case((gamma_expr.between(0.85, 0.95), 1), else_=0)).label("optimal"),
            func.sum(case((gamma_expr.between(0.9501, 1.0), 1), else_=0)).label("high_load"),
            func.sum(case((gamma_expr > 1.0, 1), else_=0)).label("above_p95"),
        )
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Vehicle.max_load > 0,
            Vehicle.max_load.isnot(None),
        )
    )
    overall_result = await db.execute(overall_query)
    overall = overall_result.one()

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "group_by": group_by,
        "norm": {"min": 0.85, "max": 0.95, "description": "Норматив γ: 85-95% (I класс груза). max_load = P95, поэтому >100% = верхние 5% рейсов"},
        "overall": {
            "total_trips_analyzed": overall.total_trips,
            "avg_gamma": round(float(overall.overall_avg_gamma), 3) if overall.overall_avg_gamma else None,
            "status": _gamma_status(float(overall.overall_avg_gamma) if overall.overall_avg_gamma else 0),
            "distribution": {
                "critical_underload": overall.critical_underload or 0,
                "underload": overall.underload or 0,
                "optimal": overall.optimal or 0,
                "high_load": overall.high_load or 0,
                "above_p95": overall.above_p95 or 0,
            },
        },
        "items": items,
    }


def _gamma_status(gamma: float) -> str:
    """
    Определить статус по значению γ.

    Щебень — груз I класса, норматив 0.85–0.95.
    Границы адаптированы под P95 как max_load:
    - < 0.70 — критический недогруз
    - 0.70–0.85 — недогруз
    - 0.85–0.95 — оптимально (норма I класса)
    - 0.95–1.00 — повышенная загрузка
    - > 1.00 — выше P95 (верхние 5% рейсов)
    """
    if gamma < 0.70:
        return "critical_underload"
    elif gamma < 0.85:
        return "underload"
    elif gamma <= 0.95:
        return "optimal"
    elif gamma <= 1.0:
        return "high_load"
    else:
        return "above_p95"


# ============================================================================
# Tц — Время цикла рейса
# ============================================================================

@router.get("/cycle-time")
async def get_cycle_time_analysis(
    start_date: date,
    end_date: date,
    group_by: str = Query("driver", enum=["driver", "vehicle", "route", "hour"]),
    min_trips: int = Query(5, ge=1, description="Минимум рейсов для включения в статистику"),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Анализ времени цикла Tц — интервал между последовательными рейсами.

    Рассчитывается как разница между timestamp текущего и предыдущего рейса
    одного водителя на одном ТС в рамках одного дня.

    Ограничения:
    - Только интервалы 10–180 минут (фильтрация аномалий)
    - Только последовательные рейсы в одну смену
    """

    # Используем оконную функцию LAG для расчёта интервалов
    # Подзапрос с расчётом интервалов
    cycle_time_sql = text("""
        WITH trip_intervals AS (
            SELECT
                t.id,
                t.trip_timestamp,
                t.driver_id,
                t.vehicle_id,
                t.origin_id,
                t.destination_id,
                d.full_name as driver_name,
                v.reg_number,
                EXTRACT(EPOCH FROM (
                    t.trip_timestamp - LAG(t.trip_timestamp) OVER (
                        PARTITION BY t.driver_id, t.vehicle_id, DATE(t.trip_timestamp)
                        ORDER BY t.trip_timestamp
                    )
                )) / 60 as cycle_minutes
            FROM trips t
            JOIN drivers d ON t.driver_id = d.id
            JOIN vehicles v ON t.vehicle_id = v.id
            WHERE DATE(t.trip_timestamp) >= :start_date
              AND DATE(t.trip_timestamp) <= :end_date
        )
        SELECT
            driver_id,
            driver_name,
            vehicle_id,
            reg_number,
            origin_id,
            destination_id,
            EXTRACT(HOUR FROM trip_timestamp) as hour,
            cycle_minutes
        FROM trip_intervals
        WHERE cycle_minutes IS NOT NULL
          AND cycle_minutes BETWEEN 10 AND 180
    """)

    result = await db.execute(cycle_time_sql, {"start_date": start_date, "end_date": end_date})
    raw_data = result.fetchall()

    if not raw_data:
        return {
            "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
            "group_by": group_by,
            "message": "Нет данных для анализа",
            "items": [],
        }

    # Агрегируем в Python (проще для разных группировок)
    from collections import defaultdict
    import statistics

    groups = defaultdict(list)

    for row in raw_data:
        if group_by == "driver":
            key = (row.driver_id, row.driver_name)
        elif group_by == "vehicle":
            key = (row.vehicle_id, row.reg_number)
        elif group_by == "route":
            key = (row.origin_id, row.destination_id)
        else:  # hour
            key = int(row.hour)

        groups[key].append(row.cycle_minutes)

    items = []
    for key, cycles in groups.items():
        if len(cycles) < min_trips:
            continue

        avg_cycle = statistics.mean(cycles)
        median_cycle = statistics.median(cycles)

        if group_by == "driver":
            item = {
                "driver_id": key[0],
                "name": key[1],
            }
        elif group_by == "vehicle":
            item = {
                "vehicle_id": key[0],
                "name": key[1],
            }
        elif group_by == "route":
            item = {
                "origin_id": key[0],
                "destination_id": key[1],
            }
        else:  # hour
            item = {
                "hour": key,
                "label": f"{key:02d}:00",
            }

        item.update({
            "intervals_count": len(cycles),
            "avg_cycle_min": round(avg_cycle, 1),
            "median_cycle_min": round(median_cycle, 1),
            "min_cycle_min": round(min(cycles), 1),
            "max_cycle_min": round(max(cycles), 1),
            "std_cycle_min": round(statistics.stdev(cycles), 1) if len(cycles) > 1 else 0,
            # Потенциальные рейсы в смену (11ч × 0.85 = 9.35ч = 561 мин)
            "potential_trips_per_shift": round(561 / avg_cycle, 1) if avg_cycle > 0 else 0,
        })
        items.append(item)

    # Сортировка по медианному времени цикла
    items.sort(key=lambda x: x["median_cycle_min"])

    # Общая статистика
    all_cycles = [c for cycles in groups.values() for c in cycles]

    # Расчёт перцентилей P5 и P95
    p5_cycle = None
    p95_cycle = None
    if len(all_cycles) >= 20:
        quantiles = statistics.quantiles(all_cycles, n=20)
        p5_cycle = round(quantiles[0], 1)   # 5-й перцентиль (индекс 0 из 19)
        p95_cycle = round(quantiles[18], 1)  # 95-й перцентиль (индекс 18 из 19)

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "group_by": group_by,
        "filter": {
            "min_cycle_min": 10,
            "max_cycle_min": 180,
            "min_trips": min_trips,
        },
        "overall": {
            "total_intervals": len(all_cycles),
            "avg_cycle_min": round(statistics.mean(all_cycles), 1) if all_cycles else None,
            "median_cycle_min": round(statistics.median(all_cycles), 1) if all_cycles else None,
            "p5_cycle_min": p5_cycle,
            "p95_cycle_min": p95_cycle,
            "potential_trips_per_shift": round(561 / statistics.mean(all_cycles), 1) if all_cycles else None,
        },
        "items": items,
    }


# ============================================================================
# Распределение Tц (гистограмма)
# ============================================================================

@router.get("/cycle-time-distribution")
async def get_cycle_time_distribution(
    start_date: date,
    end_date: date,
    bin_size: int = Query(10, ge=5, le=30, description="Размер бина в минутах"),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Распределение времени цикла для построения гистограммы.

    Возвращает количество интервалов в каждом бине (корзине).
    Используется для визуализации формы распределения и выявления асимметрии.

    Параметры:
    - bin_size: размер бина в минутах (по умолчанию 10)
    """

    # Используем тот же SQL для расчёта интервалов
    cycle_time_sql = text("""
        WITH trip_intervals AS (
            SELECT
                EXTRACT(EPOCH FROM (
                    t.trip_timestamp - LAG(t.trip_timestamp) OVER (
                        PARTITION BY t.driver_id, t.vehicle_id, DATE(t.trip_timestamp)
                        ORDER BY t.trip_timestamp
                    )
                )) / 60 as cycle_minutes
            FROM trips t
            WHERE DATE(t.trip_timestamp) >= :start_date
              AND DATE(t.trip_timestamp) <= :end_date
        )
        SELECT cycle_minutes
        FROM trip_intervals
        WHERE cycle_minutes IS NOT NULL
          AND cycle_minutes BETWEEN 10 AND 180
    """)

    result = await db.execute(cycle_time_sql, {"start_date": start_date, "end_date": end_date})
    raw_data = result.fetchall()

    if not raw_data:
        return {
            "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
            "bin_size": bin_size,
            "total_intervals": 0,
            "bins": [],
        }

    # Собираем все интервалы
    all_cycles = [float(row.cycle_minutes) for row in raw_data]

    # Создаём бины от 10 до 180 с шагом bin_size
    bins = []
    for bin_start in range(10, 180, bin_size):
        bin_end = min(bin_start + bin_size, 180)
        count = sum(1 for c in all_cycles if bin_start <= c < bin_end)
        bins.append({
            "bin_start": bin_start,
            "bin_end": bin_end,
            "label": f"{bin_start}-{bin_end}",
            "count": count,
        })

    # Добавляем последний бин для 180+ (если есть интервалы ровно 180)
    count_180 = sum(1 for c in all_cycles if c >= 180 - 0.001)
    if count_180 > 0 and bins:
        bins[-1]["count"] += count_180

    # Статистика
    avg_cycle = statistics.mean(all_cycles)
    median_cycle = statistics.median(all_cycles)
    std_cycle = statistics.stdev(all_cycles) if len(all_cycles) > 1 else 0

    # Мода (бин с максимальным количеством)
    mode_bin = max(bins, key=lambda b: b["count"]) if bins else None

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "bin_size": bin_size,
        "total_intervals": len(all_cycles),
        "statistics": {
            "mean": round(avg_cycle, 1),
            "median": round(median_cycle, 1),
            "std": round(std_cycle, 1),
            "min": round(min(all_cycles), 1),
            "max": round(max(all_cycles), 1),
            "mode_bin": mode_bin["label"] if mode_bin else None,
        },
        "bins": bins,
    }


# ============================================================================
# Псм — Производительность за смену
# ============================================================================

@router.get("/productivity")
async def get_productivity_analysis(
    start_date: date,
    end_date: date,
    group_by: str = Query("driver", enum=["driver", "vehicle", "date"]),
    shift: str = Query(None, enum=["day", "night"]),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Анализ производительности Псм — тоннаж и количество рейсов за смену.

    Смены (2 по 12 часов):
    - day (1 смена, дневная): 08:00–20:00
    - night (2 смена, ночная): 20:00–08:00

    Показатели:
    - Тонны за смену
    - Рейсы за смену
    - Средняя загрузка
    """

    # Определение смены через CASE (2 смены по 12 часов)
    # 1 смена (дневная): 08:00-20:00
    # 2 смена (ночная): 20:00-08:00
    shift_case = case(
        (func.extract("hour", Trip.trip_timestamp).between(8, 19), "day"),
        else_="night"
    )

    # Базовый фильтр
    base_filter = [
        func.date(Trip.trip_timestamp) >= start_date,
        func.date(Trip.trip_timestamp) <= end_date,
    ]

    if shift:
        if shift == "day":
            base_filter.append(func.extract("hour", Trip.trip_timestamp).between(8, 19))
        else:  # night: 20-23 и 0-7
            base_filter.append(
                or_(
                    func.extract("hour", Trip.trip_timestamp).between(20, 23),
                    func.extract("hour", Trip.trip_timestamp).between(0, 7)
                )
            )

    if group_by == "driver":
        query = (
            select(
                Driver.id.label("entity_id"),
                Driver.full_name.label("name"),
                func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
                func.count(Trip.id).label("total_trips"),
                func.sum(Trip.net_weight).label("total_tonnage"),
                func.avg(Trip.net_weight).label("avg_load"),
            )
            .join(Driver, Trip.driver_id == Driver.id)
            .where(*base_filter)
            .group_by(Driver.id, Driver.full_name)
            .order_by(func.sum(Trip.net_weight).desc())
        )

        result = await db.execute(query)
        rows = result.all()

        items = []
        for row in rows:
            work_days = row.work_days or 1
            items.append({
                "entity_id": row.entity_id,
                "name": row.name,
                "work_days": work_days,
                "total_trips": row.total_trips,
                "total_tonnage": round(float(row.total_tonnage), 1) if row.total_tonnage else 0,
                "avg_load": round(float(row.avg_load), 2) if row.avg_load else 0,
                # Производительность за смену
                "trips_per_day": round(row.total_trips / work_days, 1),
                "tonnage_per_day": round(float(row.total_tonnage) / work_days, 1) if row.total_tonnage else 0,
            })

    elif group_by == "vehicle":
        query = (
            select(
                Vehicle.id.label("entity_id"),
                Vehicle.reg_number.label("name"),
                Vehicle.vehicle_class,
                func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
                func.count(Trip.id).label("total_trips"),
                func.sum(Trip.net_weight).label("total_tonnage"),
                func.avg(Trip.net_weight).label("avg_load"),
            )
            .join(Vehicle, Trip.vehicle_id == Vehicle.id)
            .where(*base_filter)
            .group_by(Vehicle.id, Vehicle.reg_number, Vehicle.vehicle_class)
            .order_by(func.sum(Trip.net_weight).desc())
        )

        result = await db.execute(query)
        rows = result.all()

        items = []
        for row in rows:
            work_days = row.work_days or 1
            items.append({
                "entity_id": row.entity_id,
                "name": row.name,
                "vehicle_class": row.vehicle_class,
                "work_days": work_days,
                "total_trips": row.total_trips,
                "total_tonnage": round(float(row.total_tonnage), 1) if row.total_tonnage else 0,
                "avg_load": round(float(row.avg_load), 2) if row.avg_load else 0,
                "trips_per_day": round(row.total_trips / work_days, 1),
                "tonnage_per_day": round(float(row.total_tonnage) / work_days, 1) if row.total_tonnage else 0,
            })

    else:  # date
        # По датам — производительность каждого дня
        query = (
            select(
                func.date(Trip.trip_timestamp).label("date"),
                func.count(Trip.id).label("trips_count"),
                func.sum(Trip.net_weight).label("tonnage"),
                func.avg(Trip.net_weight).label("avg_load"),
                func.count(func.distinct(Trip.driver_id)).label("active_drivers"),
                func.count(func.distinct(Trip.vehicle_id)).label("active_vehicles"),
            )
            .where(*base_filter)
            .group_by(func.date(Trip.trip_timestamp))
            .order_by(func.date(Trip.trip_timestamp))
        )

        result = await db.execute(query)
        rows = result.all()

        items = [
            {
                "date": row.date.isoformat(),
                "trips_count": row.trips_count,
                "tonnage": round(float(row.tonnage), 1) if row.tonnage else 0,
                "avg_load": round(float(row.avg_load), 2) if row.avg_load else 0,
                "active_drivers": row.active_drivers,
                "active_vehicles": row.active_vehicles,
                # Производительность на единицу техники
                "trips_per_vehicle": round(row.trips_count / row.active_vehicles, 1) if row.active_vehicles else 0,
                "tonnage_per_vehicle": round(float(row.tonnage) / row.active_vehicles, 1) if row.active_vehicles and row.tonnage else 0,
            }
            for row in rows
        ]

    # Общая статистика
    overall_query = (
        select(
            func.count(Trip.id).label("total_trips"),
            func.sum(Trip.net_weight).label("total_tonnage"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
            func.count(func.distinct(Trip.driver_id)).label("unique_drivers"),
            func.count(func.distinct(Trip.vehicle_id)).label("unique_vehicles"),
        )
        .where(*base_filter)
    )
    overall_result = await db.execute(overall_query)
    overall = overall_result.one()

    work_days = overall.work_days or 1

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "group_by": group_by,
        "shift_filter": shift,
        "overall": {
            "total_trips": overall.total_trips,
            "total_tonnage": round(float(overall.total_tonnage), 1) if overall.total_tonnage else 0,
            "work_days": work_days,
            "unique_drivers": overall.unique_drivers,
            "unique_vehicles": overall.unique_vehicles,
            "avg_trips_per_day": round(overall.total_trips / work_days, 1),
            "avg_tonnage_per_day": round(float(overall.total_tonnage) / work_days, 1) if overall.total_tonnage else 0,
        },
        "items": items,
    }


# ============================================================================
# Сводка аномалий
# ============================================================================

@router.get("/anomalies")
async def get_anomalies(
    start_date: date,
    end_date: date,
    limit: int = Query(1000, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Выявление аномалий в данных:
    - Критические недогрузы (γ < 0.70)
    - Выше P95 (γ > 1.0)

    Примечание: max_load рассчитан как P95, поэтому ~5% рейсов ожидаемо будут > 1.0.
    Это не обязательно "перегруз" — без паспортных данных ТС нельзя определить
    реальное превышение грузоподъёмности.
    """

    # Недогрузы и перегрузы
    load_anomalies_query = (
        select(
            Trip.id,
            Trip.trip_timestamp,
            Driver.full_name.label("driver_name"),
            Vehicle.reg_number,
            Trip.net_weight,
            Vehicle.max_load,
            (Trip.net_weight / Vehicle.max_load).label("gamma"),
            case(
                (Trip.net_weight / Vehicle.max_load < 0.70, "critical_underload"),
                (Trip.net_weight / Vehicle.max_load > 1.0, "above_p95"),
                else_="normal"
            ).label("anomaly_type"),
        )
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .join(Driver, Trip.driver_id == Driver.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Vehicle.max_load > 0,
            Vehicle.max_load.isnot(None),
        )
        .where(
            (Trip.net_weight / Vehicle.max_load < 0.70) |
            (Trip.net_weight / Vehicle.max_load > 1.0)
        )
        .order_by(Trip.trip_timestamp.desc())
        .limit(limit)
    )

    result = await db.execute(load_anomalies_query)
    load_anomalies = result.all()

    # Статистика аномалий
    stats_query = (
        select(
            func.count(Trip.id).label("total_trips"),
            func.sum(
                case(
                    (Trip.net_weight / Vehicle.max_load < 0.70, 1),
                    else_=0
                )
            ).label("underload_count"),
            func.sum(
                case(
                    (Trip.net_weight / Vehicle.max_load > 1.0, 1),
                    else_=0
                )
            ).label("above_p95_count"),
        )
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Vehicle.max_load > 0,
            Vehicle.max_load.isnot(None),
        )
    )

    stats_result = await db.execute(stats_query)
    stats = stats_result.one()

    total = stats.total_trips or 1

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "summary": {
            "total_trips_analyzed": stats.total_trips,
            "critical_underloads": stats.underload_count or 0,
            "critical_underloads_pct": round((stats.underload_count or 0) / total * 100, 2),
            "above_p95": stats.above_p95_count or 0,
            "above_p95_pct": round((stats.above_p95_count or 0) / total * 100, 2),
            "note": "max_load = P95. Рейсы >100% — верхние 5% по весу (не обязательно перегруз)"
        },
        "load_anomalies": [
            {
                "trip_id": row.id,
                "timestamp": row.trip_timestamp.isoformat(),
                "driver_name": row.driver_name,
                "reg_number": row.reg_number,
                "net_weight": float(row.net_weight),
                "max_load": float(row.max_load),
                "gamma": round(float(row.gamma), 3),
                "anomaly_type": row.anomaly_type,
            }
            for row in load_anomalies
        ],
    }


# ============================================================================
# Тепловая карта (час × день недели)
# ============================================================================

@router.get("/heatmap")
async def get_activity_heatmap(
    start_date: date,
    end_date: date,
    metric: str = Query("trips", enum=["trips", "tonnage"]),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Тепловая карта активности по часам и дням недели.

    Показывает распределение рейсов или тоннажа по времени.
    """

    query = (
        select(
            func.extract("dow", Trip.trip_timestamp).label("weekday"),
            func.extract("hour", Trip.trip_timestamp).label("hour"),
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(
            func.extract("dow", Trip.trip_timestamp),
            func.extract("hour", Trip.trip_timestamp),
        )
    )

    result = await db.execute(query)
    rows = result.all()

    weekday_names = ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"]

    # Формат для ECharts heatmap: [[x, y, value], ...]
    data = []
    max_value = 0

    for row in rows:
        weekday = int(row.weekday)
        hour = int(row.hour)
        value = row.trips_count if metric == "trips" else float(row.tonnage or 0)
        max_value = max(max_value, value)
        data.append([hour, weekday, round(value, 1)])

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "metric": metric,
        "weekdays": weekday_names,
        "hours": [f"{h:02d}:00" for h in range(24)],
        "max_value": round(max_value, 1),
        "data": data,
    }


# ============================================================================
# Сравнение смен
# ============================================================================

@router.get("/shift-comparison")
async def get_shift_comparison(
    start_date: date,
    end_date: date,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Сравнение показателей по сменам (2 смены по 12 часов):
    - day (1 смена, дневная): 08:00–20:00
    - night (2 смена, ночная): 20:00–08:00
    """

    shift_case = case(
        (func.extract("hour", Trip.trip_timestamp).between(8, 19), "day"),
        else_="night"
    )

    query = (
        select(
            shift_case.label("shift"),
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
            func.count(func.distinct(Trip.driver_id)).label("unique_drivers"),
            func.count(func.distinct(Trip.vehicle_id)).label("unique_vehicles"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("active_days"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(shift_case)
    )

    result = await db.execute(query)
    rows = result.all()

    # Также получаем γ по сменам
    gamma_query = (
        select(
            shift_case.label("shift"),
            func.avg(Trip.net_weight / Vehicle.max_load).label("avg_gamma"),
        )
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Vehicle.max_load > 0,
            Vehicle.max_load.isnot(None),
        )
        .group_by(shift_case)
    )

    gamma_result = await db.execute(gamma_query)
    gamma_rows = {row.shift: float(row.avg_gamma) if row.avg_gamma else None for row in gamma_result.all()}

    shift_labels = {
        "day": "1 смена (08:00-20:00)",
        "night": "2 смена (20:00-08:00)",
    }

    shifts = []
    total_trips = sum(row.trips_count for row in rows) or 1

    for row in rows:
        active_days = row.active_days or 1
        shifts.append({
            "shift": row.shift,
            "label": shift_labels.get(row.shift, row.shift),
            "trips_count": row.trips_count,
            "trips_share_pct": round(row.trips_count / total_trips * 100, 1),
            "tonnage": round(float(row.tonnage), 1) if row.tonnage else 0,
            "avg_load": round(float(row.avg_load), 2) if row.avg_load else 0,
            "avg_gamma": round(gamma_rows.get(row.shift, 0) or 0, 3),
            "unique_drivers": row.unique_drivers,
            "unique_vehicles": row.unique_vehicles,
            "trips_per_day": round(row.trips_count / active_days, 1),
            "tonnage_per_day": round(float(row.tonnage) / active_days, 1) if row.tonnage else 0,
        })

    # Сортировка: day, night
    order = {"day": 0, "night": 1}
    shifts.sort(key=lambda x: order.get(x["shift"], 2))

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "shifts": shifts,
    }


# ============================================================================
# Анализ маршрутов
# ============================================================================

@router.get("/routes")
async def get_routes_analysis(
    start_date: date,
    end_date: date,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Анализ маршрутов (origin → destination).
    Показывает самые популярные маршруты и их эффективность.
    """

    query = (
        select(
            Trip.origin_id,
            Trip.destination_id,
            Location.name.label("origin_name"),
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
        )
        .join(Location, Trip.origin_id == Location.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Trip.origin_id.isnot(None),
            Trip.destination_id.isnot(None),
        )
        .group_by(Trip.origin_id, Trip.destination_id, Location.name)
        .order_by(func.sum(Trip.net_weight).desc())
        .limit(limit)
    )

    result = await db.execute(query)
    rows = result.all()

    # Получаем названия destination отдельно
    dest_ids = [row.destination_id for row in rows]
    if dest_ids:
        dest_query = select(Location.id, Location.name).where(Location.id.in_(dest_ids))
        dest_result = await db.execute(dest_query)
        dest_names = {row.id: row.name for row in dest_result.all()}
    else:
        dest_names = {}

    # Также считаем γ для маршрутов
    gamma_query = (
        select(
            Trip.origin_id,
            Trip.destination_id,
            func.avg(Trip.net_weight / Vehicle.max_load).label("avg_gamma"),
        )
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Trip.origin_id.isnot(None),
            Trip.destination_id.isnot(None),
            Vehicle.max_load > 0,
        )
        .group_by(Trip.origin_id, Trip.destination_id)
    )

    gamma_result = await db.execute(gamma_query)
    gamma_map = {(row.origin_id, row.destination_id): float(row.avg_gamma) for row in gamma_result.all()}

    total_tonnage = sum(float(row.tonnage) for row in rows) or 1

    routes = []
    for row in rows:
        gamma = gamma_map.get((row.origin_id, row.destination_id))
        routes.append({
            "origin_id": row.origin_id,
            "destination_id": row.destination_id,
            "origin_name": row.origin_name,
            "destination_name": dest_names.get(row.destination_id, "Неизвестно"),
            "trips_count": row.trips_count,
            "tonnage": round(float(row.tonnage), 1),
            "tonnage_share_pct": round(float(row.tonnage) / total_tonnage * 100, 1),
            "avg_load": round(float(row.avg_load), 2),
            "avg_gamma": round(gamma, 3) if gamma else None,
        })

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "total_routes": len(routes),
        "routes": routes,
    }


# ============================================================================
# Рейтинг эффективности водителей
# ============================================================================

@router.get("/driver-rating")
async def get_driver_rating(
    start_date: date,
    end_date: date,
    min_work_days: int = Query(10, ge=1, description="Минимум рабочих дней для включения в рейтинг"),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Композитный рейтинг эффективности водителей.

    Формула: score = 0.30×γ_norm + 0.20×trips_norm + 0.20×tonnage_norm + 0.30×work_days_norm

    Где *_norm — нормализованные значения (0-1) относительно максимума.

    Параметры:
    - min_work_days: минимальное количество рабочих дней (по умолчанию 10)
      для фильтрации случайных/временных работников
    """

    # Получаем базовые метрики
    query = (
        select(
            Driver.id.label("driver_id"),
            Driver.full_name,
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
            func.avg(Trip.net_weight).label("avg_load"),
        )
        .join(Driver, Trip.driver_id == Driver.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(Driver.id, Driver.full_name)
    )

    result = await db.execute(query)
    rows = result.all()

    # Получаем γ отдельно
    gamma_query = (
        select(
            Driver.id.label("driver_id"),
            func.avg(Trip.net_weight / Vehicle.max_load).label("avg_gamma"),
        )
        .join(Driver, Trip.driver_id == Driver.id)
        .join(Vehicle, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Vehicle.max_load > 0,
        )
        .group_by(Driver.id)
    )

    gamma_result = await db.execute(gamma_query)
    gamma_map = {row.driver_id: float(row.avg_gamma) for row in gamma_result.all()}

    # Собираем данные
    drivers_data = []
    for row in rows:
        work_days = row.work_days or 1
        gamma = gamma_map.get(row.driver_id, 0)
        drivers_data.append({
            "driver_id": row.driver_id,
            "full_name": row.full_name,
            "trips_count": row.trips_count,
            "tonnage": float(row.tonnage) if row.tonnage else 0,
            "work_days": work_days,
            "trips_per_day": row.trips_count / work_days,
            "tonnage_per_day": float(row.tonnage) / work_days if row.tonnage else 0,
            "avg_load": float(row.avg_load) if row.avg_load else 0,
            "avg_gamma": gamma,
        })

    if not drivers_data:
        return {
            "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
            "min_work_days_filter": min_work_days,
            "drivers": [],
        }

    # Фильтрация по минимальному количеству рабочих дней
    drivers_data = [d for d in drivers_data if d["work_days"] >= min_work_days]

    if not drivers_data:
        return {
            "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
            "min_work_days_filter": min_work_days,
            "formula": "score = 0.30×γ + 0.20×рейсы/день + 0.20×тоннаж/день + 0.30×раб.дни (нормализовано)",
            "total_drivers": 0,
            "drivers": [],
        }

    # Нормализация (min-max scaling)
    max_gamma = max(d["avg_gamma"] for d in drivers_data) or 1
    max_trips = max(d["trips_per_day"] for d in drivers_data) or 1
    max_tonnage = max(d["tonnage_per_day"] for d in drivers_data) or 1
    max_work_days = max(d["work_days"] for d in drivers_data) or 1

    for d in drivers_data:
        gamma_norm = d["avg_gamma"] / max_gamma if max_gamma > 0 else 0
        trips_norm = d["trips_per_day"] / max_trips if max_trips > 0 else 0
        tonnage_norm = d["tonnage_per_day"] / max_tonnage if max_tonnage > 0 else 0
        work_days_norm = d["work_days"] / max_work_days if max_work_days > 0 else 0

        # Композитный балл: 30% γ + 20% рейсы + 20% тоннаж + 30% раб. дни
        d["score"] = round(0.30 * gamma_norm + 0.20 * trips_norm + 0.20 * tonnage_norm + 0.30 * work_days_norm, 3)
        d["gamma_norm"] = round(gamma_norm, 3)
        d["trips_norm"] = round(trips_norm, 3)
        d["tonnage_norm"] = round(tonnage_norm, 3)
        d["work_days_norm"] = round(work_days_norm, 3)

    # Сортировка по рейтингу
    drivers_data.sort(key=lambda x: x["score"], reverse=True)

    # Добавляем ранг
    for i, d in enumerate(drivers_data, 1):
        d["rank"] = i
        d["tonnage"] = round(d["tonnage"], 1)
        d["trips_per_day"] = round(d["trips_per_day"], 1)
        d["tonnage_per_day"] = round(d["tonnage_per_day"], 1)
        d["avg_load"] = round(d["avg_load"], 2)
        d["avg_gamma"] = round(d["avg_gamma"], 3)

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "min_work_days_filter": min_work_days,
        "formula": "score = 0.30×γ + 0.20×рейсы/день + 0.20×тоннаж/день + 0.30×раб.дни (нормализовано)",
        "total_drivers": len(drivers_data),
        "drivers": drivers_data,
    }


# ============================================================================
# Грузопотоки (Sankey)
# ============================================================================

@router.get("/cargo-flow")
async def get_cargo_flow(
    start_date: date,
    end_date: date,
    min_tonnage: float = Query(100, ge=0, description="Минимальный тоннаж для включения в диаграмму"),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Данные для Sankey-диаграммы грузопотоков.

    Показывает потоки груза от точек погрузки к точкам выгрузки.
    Узлы сортируются по суммарному тоннажу (наиболее загруженные сверху).
    """

    query = (
        select(
            Trip.origin_id,
            Trip.destination_id,
            func.sum(Trip.net_weight).label("tonnage"),
            func.count(Trip.id).label("trips_count"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Trip.origin_id.isnot(None),
            Trip.destination_id.isnot(None),
        )
        .group_by(Trip.origin_id, Trip.destination_id)
        .having(func.sum(Trip.net_weight) >= min_tonnage)
        .order_by(func.sum(Trip.net_weight).desc())
    )

    result = await db.execute(query)
    rows = result.all()

    # Собираем все уникальные location IDs
    location_ids = set()
    for row in rows:
        location_ids.add(row.origin_id)
        location_ids.add(row.destination_id)

    # Получаем названия локаций
    if location_ids:
        loc_query = select(Location.id, Location.name, Location.location_type).where(Location.id.in_(location_ids))
        loc_result = await db.execute(loc_query)
        locations = {row.id: {"name": row.name, "type": row.location_type} for row in loc_result.all()}
    else:
        locations = {}

    # Считаем суммарный тоннаж для каждого origin и destination
    origin_tonnage = {}
    dest_tonnage = {}
    for row in rows:
        origin_tonnage[row.origin_id] = origin_tonnage.get(row.origin_id, 0) + float(row.tonnage)
        dest_tonnage[row.destination_id] = dest_tonnage.get(row.destination_id, 0) + float(row.tonnage)

    # Сортируем origins и destinations по тоннажу (убывание)
    sorted_origins = sorted(origin_tonnage.keys(), key=lambda x: origin_tonnage[x], reverse=True)
    sorted_dests = sorted(dest_tonnage.keys(), key=lambda x: dest_tonnage[x], reverse=True)

    # Формируем узлы (nodes) и связи (links) для Sankey
    nodes = []
    node_index = {}

    # Добавляем origins в порядке убывания тоннажа
    for origin_id in sorted_origins:
        loc = locations.get(origin_id, {"name": f"Loc_{origin_id}", "type": "unknown"})
        node_name = f"[О] {loc['name']}"
        node_index[("origin", origin_id)] = len(nodes)
        nodes.append({
            "name": node_name,
            "type": "origin",
            "location_type": loc["type"],
            "total_tonnage": round(origin_tonnage[origin_id], 1),
        })

    # Добавляем destinations в порядке убывания тоннажа
    for dest_id in sorted_dests:
        loc = locations.get(dest_id, {"name": f"Loc_{dest_id}", "type": "unknown"})
        node_name = f"[Н] {loc['name']}"
        node_index[("destination", dest_id)] = len(nodes)
        nodes.append({
            "name": node_name,
            "type": "destination",
            "location_type": loc["type"],
            "total_tonnage": round(dest_tonnage[dest_id], 1),
        })

    # Формируем связи
    links = []
    for row in rows:
        source_idx = node_index.get(("origin", row.origin_id))
        target_idx = node_index.get(("destination", row.destination_id))
        if source_idx is not None and target_idx is not None:
            links.append({
                "source": source_idx,
                "target": target_idx,
                "value": round(float(row.tonnage), 1),
                "trips_count": row.trips_count,
            })

    total_tonnage = sum(link["value"] for link in links)

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "min_tonnage_filter": min_tonnage,
        "sort_by": "tonnage_desc",
        "total_tonnage": round(total_tonnage, 1),
        "nodes_count": len(nodes),
        "links_count": len(links),
        "origins_count": len(sorted_origins),
        "destinations_count": len(sorted_dests),
        "nodes": nodes,
        "links": links,
    }


# ============================================================================
# Коэффициент использования ТС (аппроксимация КТГ)
# ============================================================================

@router.get("/vehicle-utilization")
async def get_vehicle_utilization(
    start_date: date,
    end_date: date,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Коэффициент использования ТС — аппроксимация КТГ (коэффициента технической готовности).

    utilization = work_days / total_period_days

    Показывает, какую долю периода каждое ТС было активно.
    """

    # Считаем общее количество дней в периоде
    total_days = (end_date - start_date).days + 1

    query = (
        select(
            Vehicle.id.label("vehicle_id"),
            Vehicle.reg_number,
            Vehicle.vehicle_class,
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
        )
        .join(Trip, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(Vehicle.id, Vehicle.reg_number, Vehicle.vehicle_class)
        .order_by(func.count(func.distinct(func.date(Trip.trip_timestamp))).desc())
    )

    result = await db.execute(query)
    rows = result.all()

    vehicles = []
    for row in rows:
        utilization = row.work_days / total_days if total_days > 0 else 0
        vehicles.append({
            "vehicle_id": row.vehicle_id,
            "reg_number": row.reg_number,
            "vehicle_class": row.vehicle_class,
            "work_days": row.work_days,
            "total_days": total_days,
            "utilization": round(utilization, 3),
            "utilization_pct": round(utilization * 100, 1),
            "trips_count": row.trips_count,
            "tonnage": round(float(row.tonnage), 1) if row.tonnage else 0,
            "trips_per_work_day": round(row.trips_count / row.work_days, 1) if row.work_days > 0 else 0,
        })

    # Средний коэффициент использования
    avg_utilization = sum(v["utilization"] for v in vehicles) / len(vehicles) if vehicles else 0

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "total_period_days": total_days,
        "avg_utilization": round(avg_utilization, 3),
        "avg_utilization_pct": round(avg_utilization * 100, 1),
        "vehicles": vehicles,
    }


# ============================================================================
# Эффективность точек погрузки (экскаваторов)
# ============================================================================

@router.get("/loading-points")
async def get_loading_points_efficiency(
    start_date: date,
    end_date: date,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Анализ эффективности точек погрузки (экскаваторов).

    Показывает среднюю загрузку по каждой точке погрузки (origin)
    и отклонение от общего среднего.
    """

    # Общая средняя загрузка за период
    avg_query = (
        select(func.avg(Trip.net_weight).label("overall_avg"))
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Trip.origin_id.isnot(None),
        )
    )
    avg_result = await db.execute(avg_query)
    overall_avg = float(avg_result.scalar() or 0)

    # Статистика по каждой точке погрузки
    query = (
        select(
            Trip.origin_id,
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Trip.origin_id.isnot(None),
        )
        .group_by(Trip.origin_id)
        .order_by(func.count(Trip.id).desc())
    )

    result = await db.execute(query)
    rows = result.all()

    # Получаем названия локаций
    location_ids = [row.origin_id for row in rows]
    locations_query = select(Location.id, Location.name, Location.location_type).where(
        Location.id.in_(location_ids)
    )
    locations_result = await db.execute(locations_query)
    locations = {loc.id: {"name": loc.name, "type": loc.location_type} for loc in locations_result.all()}

    loading_points = []
    for row in rows:
        loc = locations.get(row.origin_id, {"name": f"Точка_{row.origin_id}", "type": "unknown"})
        avg_load = float(row.avg_load) if row.avg_load else 0
        deviation = ((avg_load - overall_avg) / overall_avg * 100) if overall_avg > 0 else 0

        # Статус на основе отклонения
        if deviation < -15:
            status = "critical"
        elif deviation < -5:
            status = "warning"
        elif deviation > 10:
            status = "excellent"
        else:
            status = "normal"

        loading_points.append({
            "origin_id": row.origin_id,
            "name": loc["name"],
            "location_type": loc["type"],
            "trips_count": row.trips_count,
            "tonnage": round(float(row.tonnage), 1) if row.tonnage else 0,
            "avg_load": round(avg_load, 2),
            "deviation_pct": round(deviation, 1),
            "status": status,
        })

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "overall_avg_load": round(overall_avg, 2),
        "total_points": len(loading_points),
        "loading_points": loading_points,
    }


# ============================================================================
# Загрузка по типу груза
# ============================================================================

@router.get("/cargo-loading")
async def get_cargo_loading(
    start_date: date,
    end_date: date,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Средняя загрузка по типам груза.

    Показывает, как тип груза влияет на среднюю загрузку.
    Разная плотность груза объясняет вариацию γ.
    """

    query = (
        select(
            Trip.cargo_type_id,
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
            Trip.cargo_type_id.isnot(None),
        )
        .group_by(Trip.cargo_type_id)
        .order_by(func.count(Trip.id).desc())
    )

    result = await db.execute(query)
    rows = result.all()

    # Получаем названия типов груза
    cargo_type_ids = [row.cargo_type_id for row in rows]
    cargo_query = select(CargoType.id, CargoType.name).where(
        CargoType.id.in_(cargo_type_ids)
    )
    cargo_result = await db.execute(cargo_query)
    cargo_types = {ct.id: ct.name for ct in cargo_result.all()}

    cargo_loading = []
    for row in rows:
        cargo_name = cargo_types.get(row.cargo_type_id, f"Груз_{row.cargo_type_id}")

        cargo_loading.append({
            "cargo_type_id": row.cargo_type_id,
            "name": cargo_name,
            "trips_count": row.trips_count,
            "tonnage": round(float(row.tonnage), 1) if row.tonnage else 0,
            "avg_load": round(float(row.avg_load), 2) if row.avg_load else 0,
        })

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "total_cargo_types": len(cargo_loading),
        "cargo_types": cargo_loading,
    }
