from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, func, select

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.config import settings

router = APIRouter()


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        db_status = "disconnected"

    return {
        "status": "healthy" if db_status == "connected" else "unhealthy",
        "version": settings.version,
        "database": db_status,
    }


@router.get("/meta/period")
async def get_period(
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    from app.models.trip import Trip

    result = await db.execute(
        select(
            func.min(Trip.trip_timestamp).label("min_date"),
            func.max(Trip.trip_timestamp).label("max_date"),
            func.count(Trip.id).label("total_trips"),
        )
    )
    row = result.one()

    min_date = row.min_date
    max_date = row.max_date
    total_days = (max_date.date() - min_date.date()).days + 1 if min_date and max_date else 0

    return {
        "min_date": min_date.date().isoformat() if min_date else None,
        "max_date": max_date.date().isoformat() if max_date else None,
        "total_days": total_days,
        "total_trips": row.total_trips,
    }
