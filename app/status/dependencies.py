"""Status module dependencies."""

from typing import Annotated

from fastapi import Depends

from app.core.dependencies import DbSession
from app.status.service import StatusService


async def get_status_service(db: DbSession) -> StatusService:
    return StatusService(db)


StatusSvc = Annotated[StatusService, Depends(get_status_service)]
