from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models import CargoType

router = APIRouter()


@router.get("")
async def get_cargo_types(
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
):
    result = await db.execute(select(CargoType).order_by(CargoType.name))
    cargo_types = result.scalars().all()

    return {
        "items": [
            {
                "id": ct.id,
                "name": ct.name,
                "category": ct.category,
            }
            for ct in cargo_types
        ],
        "total_count": len(cargo_types),
    }
