from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Vehicle, Trip

router = APIRouter()


@router.get("")
async def get_vehicles(
    vehicle_class: str | None = None,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    query = select(Vehicle).order_by(Vehicle.reg_number)

    if vehicle_class:
        query = query.where(Vehicle.vehicle_class == vehicle_class)

    result = await db.execute(query)
    vehicles = result.scalars().all()

    return {
        "items": [
            {
                "id": v.id,
                "reg_number": v.reg_number,
                "vehicle_class": v.vehicle_class,
                "typical_tare": float(v.typical_tare) if v.typical_tare else None,
                "max_load": float(v.max_load) if v.max_load else None,
            }
            for v in vehicles
        ],
        "total_count": len(vehicles),
    }


@router.get("/{vehicle_id}")
async def get_vehicle(
    vehicle_id: int,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    result = await db.execute(
        select(Vehicle).where(Vehicle.id == vehicle_id)
    )
    vehicle = result.scalar_one_or_none()

    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    stats_result = await db.execute(
        select(
            func.count(Trip.id).label("total_trips"),
            func.sum(Trip.net_weight).label("total_tonnage"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
            func.count(func.distinct(Trip.driver_id)).label("unique_drivers"),
        ).where(Trip.vehicle_id == vehicle_id)
    )
    stats = stats_result.one()

    return {
        "id": vehicle.id,
        "reg_number": vehicle.reg_number,
        "vehicle_class": vehicle.vehicle_class,
        "typical_tare": float(vehicle.typical_tare) if vehicle.typical_tare else None,
        "max_load": float(vehicle.max_load) if vehicle.max_load else None,
        "stats": {
            "total_trips": stats.total_trips or 0,
            "total_tonnage": float(stats.total_tonnage) if stats.total_tonnage else 0,
            "work_days": stats.work_days or 0,
            "unique_drivers": stats.unique_drivers or 0,
        },
    }
