"""Admin dependencies."""

from app.admin.services import AdminService
from app.core.dependencies import DbSession


async def get_admin_service(db: DbSession) -> AdminService:
    return AdminService(db)
