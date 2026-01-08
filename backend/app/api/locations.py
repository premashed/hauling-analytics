from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import Location

router = APIRouter()


@router.get("")
async def get_locations(
    location_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    query = select(Location).order_by(Location.name)

    if location_type:
        query = query.where(Location.location_type == location_type)

    result = await db.execute(query)
    locations = result.scalars().all()

    return {
        "items": [
            {
                "id": loc.id,
                "name": loc.name,
                "location_type": loc.location_type,
                "elevation": float(loc.elevation) if loc.elevation else None,
            }
            for loc in locations
        ],
        "total_count": len(locations),
    }
