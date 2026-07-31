"""Location dependencies."""

from app.core.dependencies import DbSession
from app.database.redis import get_redis
from app.location.services import LocationService


async def get_location_service(db: DbSession) -> LocationService:
    return LocationService(db, get_redis())
