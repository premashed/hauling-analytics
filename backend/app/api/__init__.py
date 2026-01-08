from fastapi import APIRouter

from app.api import health, auth, drivers, vehicles, cargo_types, locations, trips, stats, analytics

router = APIRouter()

router.include_router(health.router, tags=["health"])
router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(drivers.router, prefix="/drivers", tags=["drivers"])
router.include_router(vehicles.router, prefix="/vehicles", tags=["vehicles"])
router.include_router(cargo_types.router, prefix="/cargo-types", tags=["cargo-types"])
router.include_router(locations.router, prefix="/locations", tags=["locations"])
router.include_router(trips.router, prefix="/trips", tags=["trips"])
router.include_router(stats.router, prefix="/stats", tags=["stats"])
router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
