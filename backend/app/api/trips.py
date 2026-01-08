from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from datetime import date
from math import ceil

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Trip, Driver, Vehicle, CargoType, Location

router = APIRouter()
@router.get("")
async def get_trips(
    start_date: date | None = None,
    end_date: date | None = None,
    driver_id: int | None = None,
    vehicle_id: int | None = None,
    cargo_type_id: int | None = None,
    origin_id: int | None = None,
    destination_id: int | None = None,
    is_suspicious: bool | None = None,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=100),
    sort_by: str = "trip_timestamp",
    order: str = "desc",
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):

    query = select(Trip).options(
        selectinload(Trip.driver),
        selectinload(Trip.vehicle),
        selectinload(Trip.cargo_type),
        selectinload(Trip.origin),
        selectinload(Trip.destination),
    )


    if start_date:
        query = query.where(func.date(Trip.trip_timestamp) >= start_date)
    if end_date:
        query = query.where(func.date(Trip.trip_timestamp) <= end_date)
    if driver_id:
        query = query.where(Trip.driver_id == driver_id)
    if vehicle_id:
        query = query.where(Trip.vehicle_id == vehicle_id)
    if cargo_type_id:
        query = query.where(Trip.cargo_type_id == cargo_type_id)
    if origin_id:
        query = query.where(Trip.origin_id == origin_id)
    if destination_id:
        query = query.where(Trip.destination_id == destination_id)
    if is_suspicious is not None:
        query = query.where(Trip.is_suspicious == is_suspicious)


    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar()


    sort_column = getattr(Trip, sort_by, Trip.trip_timestamp)
    if order == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())


    offset = (page - 1) * per_page
    query = query.offset(offset).limit(per_page)

    result = await db.execute(query)
    trips = result.scalars().all()

    return {
        "items": [
            {
                "id": t.id,
                "external_id": str(t.external_id),
                "trip_timestamp": t.trip_timestamp.isoformat(),
                "driver": {"id": t.driver.id, "full_name": t.driver.full_name} if t.driver else None,
                "vehicle": {
                    "id": t.vehicle.id,
                    "reg_number": t.vehicle.reg_number,
                    "vehicle_class": t.vehicle.vehicle_class,
                } if t.vehicle else None,
                "cargo_type": {"id": t.cargo_type.id, "name": t.cargo_type.name} if t.cargo_type else None,
                "origin": {"id": t.origin.id, "name": t.origin.name} if t.origin else None,
                "destination": {"id": t.destination.id, "name": t.destination.name} if t.destination else None,
                "gross_weight": float(t.gross_weight),
                "tare_weight": float(t.tare_weight),
                "net_weight": float(t.net_weight),
                "is_suspicious": t.is_suspicious,
            }
            for t in trips
        ],
        "pagination": {
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": ceil(total / per_page) if total > 0 else 0,
        },
    }
@router.get("/export")
async def export_trips(
    start_date: date | None = None,
    end_date: date | None = None,
    driver_id: int | None = None,
    vehicle_id: int | None = None,
    sort_by: str = "trip_timestamp",
    order: str = "desc",
    limit: int = Query(default=10000, ge=1, le=50000),
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    """
    Экспорт рейсов без пагинации (для CSV/Excel).
    """
    query = select(Trip).options(
        selectinload(Trip.driver),
        selectinload(Trip.vehicle),
        selectinload(Trip.origin),
        selectinload(Trip.destination),
    )

    if start_date:
        query = query.where(func.date(Trip.trip_timestamp) >= start_date)
    if end_date:
        query = query.where(func.date(Trip.trip_timestamp) <= end_date)
    if driver_id:
        query = query.where(Trip.driver_id == driver_id)
    if vehicle_id:
        query = query.where(Trip.vehicle_id == vehicle_id)


    sort_column = getattr(Trip, sort_by, Trip.trip_timestamp)
    if order == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())

    query = query.limit(limit)

    result = await db.execute(query)
    trips = result.scalars().all()

    return {
        "items": [
            {
                "id": t.id,
                "trip_timestamp": t.trip_timestamp.isoformat(),
                "driver": t.driver.full_name if t.driver else None,
                "vehicle": t.vehicle.reg_number if t.vehicle else None,
                "origin": t.origin.name if t.origin else None,
                "destination": t.destination.name if t.destination else None,
                "gross_weight": float(t.gross_weight),
                "tare_weight": float(t.tare_weight),
                "net_weight": float(t.net_weight),
            }
            for t in trips
        ],
        "total": len(trips),
    }
@router.get("/{trip_id}")
async def get_trip(
    trip_id: int,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    result = await db.execute(
        select(Trip)
        .options(
            selectinload(Trip.driver),
            selectinload(Trip.vehicle),
            selectinload(Trip.cargo_type),
            selectinload(Trip.origin),
            selectinload(Trip.destination),
        )
        .where(Trip.id == trip_id)
    )
    trip = result.scalar_one_or_none()

    if not trip:
        raise HTTPException(status_code=404, detail="Рейс не найден")

    return {
        "id": trip.id,
        "external_id": str(trip.external_id),
        "trip_timestamp": trip.trip_timestamp.isoformat(),
        "driver": {
            "id": trip.driver.id,
            "full_name": trip.driver.full_name,
        } if trip.driver else None,
        "vehicle": {
            "id": trip.vehicle.id,
            "reg_number": trip.vehicle.reg_number,
            "vehicle_class": trip.vehicle.vehicle_class,
            "typical_tare": float(trip.vehicle.typical_tare) if trip.vehicle.typical_tare else None,
            "max_load": float(trip.vehicle.max_load) if trip.vehicle.max_load else None,
        } if trip.vehicle else None,
        "cargo_type": {
            "id": trip.cargo_type.id,
            "name": trip.cargo_type.name,
            "category": trip.cargo_type.category,
        } if trip.cargo_type else None,
        "origin": {
            "id": trip.origin.id,
            "name": trip.origin.name,
            "location_type": trip.origin.location_type,
            "elevation": float(trip.origin.elevation) if trip.origin.elevation else None,
        } if trip.origin else None,
        "destination": {
            "id": trip.destination.id,
            "name": trip.destination.name,
            "location_type": trip.destination.location_type,
            "elevation": float(trip.destination.elevation) if trip.destination.elevation else None,
        } if trip.destination else None,
        "gross_weight": float(trip.gross_weight),
        "tare_weight": float(trip.tare_weight),
        "net_weight": float(trip.net_weight),
        "driver_name_original": trip.driver_name_original,
        "is_suspicious": trip.is_suspicious,
        "created_at": trip.created_at.isoformat(),
    }
