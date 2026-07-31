"""Group module dependencies."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.groups.services import GroupService


async def get_group_service(db: AsyncSession = Depends(get_db)) -> GroupService:
    return GroupService(db)
