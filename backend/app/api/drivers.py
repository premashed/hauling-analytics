from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Driver, Trip

router = APIRouter()


@router.get("")
async def get_drivers(
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    query = select(Driver).order_by(Driver.full_name)

    if search:
        query = query.where(Driver.full_name.ilike(f"%{search}%"))

    result = await db.execute(query)
    drivers = result.scalars().all()

    return {
        "items": [{"id": d.id, "full_name": d.full_name} for d in drivers],
        "total_count": len(drivers),
    }


@router.get("/{driver_id}")
async def get_driver(
    driver_id: int,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    result = await db.execute(
        select(Driver).where(Driver.id == driver_id)
    )
    driver = result.scalar_one_or_none()

    if not driver:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Driver not found")

    # Get stats
    stats_result = await db.execute(
        select(
            func.count(Trip.id).label("total_trips"),
            func.sum(Trip.net_weight).label("total_tonnage"),
            func.count(func.distinct(func.date(Trip.trip_timestamp))).label("work_days"),
            func.min(Trip.trip_timestamp).label("first_trip"),
            func.max(Trip.trip_timestamp).label("last_trip"),
        ).where(Trip.driver_id == driver_id)
    )
    stats = stats_result.one()

    return {
        "id": driver.id,
        "full_name": driver.full_name,
        "original_variants": driver.original_variants,
        "stats": {
            "total_trips": stats.total_trips or 0,
            "total_tonnage": float(stats.total_tonnage) if stats.total_tonnage else 0,
            "work_days": stats.work_days or 0,
            "first_trip": stats.first_trip.isoformat() if stats.first_trip else None,
            "last_trip": stats.last_trip.isoformat() if stats.last_trip else None,
        },
    }
