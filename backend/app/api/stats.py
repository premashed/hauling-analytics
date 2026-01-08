from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case
from datetime import date

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Trip, Driver, Vehicle, CargoType, Location

router = APIRouter()


@router.get("/summary")
async def get_summary(
    start_date: date,
    end_date: date,
    driver_id: int | None = None,
    vehicle_id: int | None = None,
    cargo_type_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    query = select(
        func.count(Trip.id).label("total_trips"),
        func.sum(Trip.net_weight).label("total_tonnage"),
        func.count(func.distinct(Trip.driver_id)).label("unique_drivers"),
        func.count(func.distinct(Trip.vehicle_id)).label("unique_vehicles"),
        func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
    ).where(
        func.date(Trip.trip_timestamp) >= start_date,
        func.date(Trip.trip_timestamp) <= end_date,
    )

    if driver_id:
        query = query.where(Trip.driver_id == driver_id)
    if vehicle_id:
        query = query.where(Trip.vehicle_id == vehicle_id)
    if cargo_type_id:
        query = query.where(Trip.cargo_type_id == cargo_type_id)

    result = await db.execute(query)
    row = result.one()

    total_trips = row.total_trips or 0
    total_tonnage = float(row.total_tonnage) if row.total_tonnage else 0
    work_days = row.work_days or 1

    return {
        "period": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
        "metrics": {
            "total_trips": total_trips,
            "total_tonnage": round(total_tonnage, 1),
            "unique_drivers": row.unique_drivers or 0,
            "unique_vehicles": row.unique_vehicles or 0,
            "work_days": work_days,
            "avg_trips_per_day": round(total_trips / work_days, 1),
            "avg_tonnage_per_day": round(total_tonnage / work_days, 1),
            "avg_load_per_trip": round(total_tonnage / total_trips, 2) if total_trips > 0 else 0,
        },
    }


@router.get("/by-driver")
async def get_stats_by_driver(
    start_date: date,
    end_date: date,
    sort_by: str = "total_tonnage",
    order: str = "desc",
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    query = (
        select(
            Driver.id.label("driver_id"),
            Driver.full_name,
            func.count(Trip.id).label("total_trips"),
            func.sum(Trip.net_weight).label("total_tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
        )
        .join(Trip, Trip.driver_id == Driver.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(Driver.id, Driver.full_name)
    )

    
    sort_map = {
        "total_trips": func.count(Trip.id),
        "total_tonnage": func.sum(Trip.net_weight),
        "avg_load": func.avg(Trip.net_weight),
        "work_days": func.count(func.distinct(func.date(Trip.trip_timestamp))),
    }
    sort_col = sort_map.get(sort_by, sort_map["total_tonnage"])
    query = query.order_by(sort_col.desc() if order == "desc" else sort_col.asc())
    query = query.limit(limit)

    result = await db.execute(query)
    rows = result.all()

    
    count_result = await db.execute(
        select(func.count(func.distinct(Trip.driver_id)))
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
    )
    total_count = count_result.scalar()

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "items": [
            {
                "driver_id": row.driver_id,
                "full_name": row.full_name,
                "total_trips": row.total_trips,
                "total_tonnage": round(float(row.total_tonnage), 1),
                "avg_load": round(float(row.avg_load), 2),
                "work_days": row.work_days,
                "avg_trips_per_day": round(row.total_trips / row.work_days, 2) if row.work_days else 0,
            }
            for row in rows
        ],
        "total_count": total_count,
    }


@router.get("/by-vehicle")
async def get_stats_by_vehicle(
    start_date: date,
    end_date: date,
    vehicle_class: str | None = None,
    sort_by: str = "total_tonnage",
    order: str = "desc",
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    query = (
        select(
            Vehicle.id.label("vehicle_id"),
            Vehicle.reg_number,
            Vehicle.vehicle_class,
            Vehicle.typical_tare,
            Vehicle.max_load,
            func.count(Trip.id).label("total_trips"),
            func.sum(Trip.net_weight).label("total_tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
        )
        .join(Trip, Trip.vehicle_id == Vehicle.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(Vehicle.id)
    )

    if vehicle_class:
        query = query.where(Vehicle.vehicle_class == vehicle_class)

    sort_map = {
        "total_trips": func.count(Trip.id),
        "total_tonnage": func.sum(Trip.net_weight),
        "avg_load": func.avg(Trip.net_weight),
        "work_days": func.count(func.distinct(func.date(Trip.trip_timestamp))),
    }
    sort_col = sort_map.get(sort_by, sort_map["total_tonnage"])
    query = query.order_by(sort_col.desc() if order == "desc" else sort_col.asc())
    query = query.limit(limit)

    result = await db.execute(query)
    rows = result.all()

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "items": [
            {
                "vehicle_id": row.vehicle_id,
                "reg_number": row.reg_number,
                "vehicle_class": row.vehicle_class,
                "typical_tare": float(row.typical_tare) if row.typical_tare else None,
                "max_load": float(row.max_load) if row.max_load else None,
                "total_trips": row.total_trips,
                "total_tonnage": round(float(row.total_tonnage), 1),
                "avg_load": round(float(row.avg_load), 2),
                "work_days": row.work_days,
                "avg_trips_per_day": round(row.total_trips / row.work_days, 1) if row.work_days else 0,
            }
            for row in rows
        ],
        "total_count": len(rows),
    }


@router.get("/by-cargo")
async def get_stats_by_cargo(
    start_date: date,
    end_date: date,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    
    total_result = await db.execute(
        select(
            func.count(Trip.id).label("total_trips"),
            func.sum(Trip.net_weight).label("total_tonnage"),
        ).where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
    )
    totals = total_result.one()
    total_trips = totals.total_trips or 1
    total_tonnage = float(totals.total_tonnage) if totals.total_tonnage else 1

    query = (
        select(
            CargoType.id.label("cargo_type_id"),
            CargoType.name,
            CargoType.category,
            func.count(Trip.id).label("trips"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
        )
        .join(Trip, Trip.cargo_type_id == CargoType.id)
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(CargoType.id)
        .order_by(func.sum(Trip.net_weight).desc())
    )

    result = await db.execute(query)
    rows = result.all()

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "items": [
            {
                "cargo_type_id": row.cargo_type_id,
                "name": row.name,
                "category": row.category,
                "total_trips": row.trips,
                "total_tonnage": round(float(row.tonnage), 1),
                "share_trips_pct": round(row.trips / total_trips * 100, 1),
                "share_tonnage_pct": round(float(row.tonnage) / total_tonnage * 100, 1),
                "avg_load": round(float(row.avg_load), 2),
            }
            for row in rows
        ],
    }


@router.get("/time-series")
async def get_time_series(
    start_date: date,
    end_date: date,
    group_by: str = "day",
    metric: str = "trips",
    driver_id: int | None = None,
    vehicle_id: int | None = None,
    cargo_type_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    
    if group_by == "day":
        period_col = func.date(Trip.trip_timestamp)
    elif group_by == "week":
        period_col = func.date_trunc("week", Trip.trip_timestamp)
    elif group_by == "month":
        period_col = func.date_trunc("month", Trip.trip_timestamp)
    else:
        period_col = func.date(Trip.trip_timestamp)

    query = (
        select(
            period_col.label("period"),
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
            func.avg(Trip.net_weight).label("avg_load"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(period_col)
        .order_by(period_col)
    )

    if driver_id:
        query = query.where(Trip.driver_id == driver_id)
    if vehicle_id:
        query = query.where(Trip.vehicle_id == vehicle_id)
    if cargo_type_id:
        query = query.where(Trip.cargo_type_id == cargo_type_id)

    result = await db.execute(query)
    rows = result.all()

    metric_map = {
        "trips": lambda r: r.trips_count,
        "tonnage": lambda r: round(float(r.tonnage), 1) if r.tonnage else 0,
        "avg_load": lambda r: round(float(r.avg_load), 2) if r.avg_load else 0,
    }
    get_value = metric_map.get(metric, metric_map["trips"])

    # Преобразуем результаты в словарь для быстрого поиска
    data_by_period = {}
    for row in rows:
        period_key = row.period.isoformat() if hasattr(row.period, "isoformat") else str(row.period)
        data_by_period[period_key] = {
            "period": period_key,
            "value": get_value(row),
            "trips_count": row.trips_count,
        }

    # Для группировки по дням — заполняем пропущенные даты нулями
    if group_by == "day":
        from datetime import timedelta
        all_data = []
        current = start_date
        while current <= end_date:
            period_key = current.isoformat()
            if period_key in data_by_period:
                all_data.append(data_by_period[period_key])
            else:
                all_data.append({
                    "period": period_key,
                    "value": 0,
                    "trips_count": 0,
                })
            current += timedelta(days=1)
    else:
        all_data = list(data_by_period.values())

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "group_by": group_by,
        "metric": metric,
        "data": all_data,
    }


@router.get("/distribution")
async def get_distribution(
    start_date: date,
    end_date: date,
    dimension: str,
    metric: str = "trips",
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    
    if dimension == "hour":
        dim_col = func.extract("hour", Trip.trip_timestamp)
        labels = {i: f"{i:02d}:00" for i in range(24)}
    elif dimension == "weekday":
        dim_col = func.extract("dow", Trip.trip_timestamp)
        labels = {
            0: "Воскресенье", 1: "Понедельник", 2: "Вторник",
            3: "Среда", 4: "Четверг", 5: "Пятница", 6: "Суббота",
        }
    elif dimension == "shift":
        dim_col = case(
            (func.extract("hour", Trip.trip_timestamp).between(8, 19), "day"),
            else_="night",
        )
        labels = {"day": "1 смена (08:00-20:00)", "night": "2 смена (20:00-08:00)"}
    else:
        dim_col = func.extract("hour", Trip.trip_timestamp)
        labels = {i: f"{i:02d}:00" for i in range(24)}

    query = (
        select(
            dim_col.label("dim"),
            func.count(Trip.id).label("trips_count"),
            func.sum(Trip.net_weight).label("tonnage"),
        )
        .where(
            func.date(Trip.trip_timestamp) >= start_date,
            func.date(Trip.trip_timestamp) <= end_date,
        )
        .group_by(dim_col)
        .order_by(dim_col)
    )

    result = await db.execute(query)
    rows = result.all()

    total = sum(r.trips_count if metric == "trips" else float(r.tonnage or 0) for r in rows)
    total = total or 1

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
        "dimension": dimension,
        "metric": metric,
        "data": [
            {
                "label": labels.get(int(row.dim) if isinstance(row.dim, (int, float)) else row.dim, str(row.dim)),
                "value": row.trips_count if metric == "trips" else round(float(row.tonnage or 0), 1),
                "share_pct": round(
                    (row.trips_count if metric == "trips" else float(row.tonnage or 0)) / total * 100, 1
                ),
            }
            for row in rows
        ],
    }
