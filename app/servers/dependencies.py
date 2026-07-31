"""Server module FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends

from app.core.dependencies import DbSession
from app.servers.services.server_service import ServerService


async def get_server_service(db: DbSession) -> ServerService:
    return ServerService(db)


ServerSvc = Annotated[ServerService, Depends(get_server_service)]
