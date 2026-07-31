"""Search dependencies."""

from app.core.dependencies import DbSession
from app.search.services import SearchService


async def get_search_service(db: DbSession) -> SearchService:
    return SearchService(db)
