"""Administrative API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.admin.dependencies import get_admin_service
from app.admin.schemas import (
    AdminGroupResponse,
    AdminUserResponse,
    AnalyticsResponse,
    AuditLogResponse,
    DashboardResponse,
    ReportResponse,
    UserActionRequest,
    UserRoleRequest,
)
from app.admin.services import AdminService
from app.core.dependencies import AdminUser

router = APIRouter(prefix="/admin", tags=["Admin"])
Service = Annotated[AdminService, Depends(get_admin_service)]


def _request_info(request: Request) -> tuple[str | None, str | None]:
    return (
        request.client.host if request.client else None,
        request.headers.get("user-agent"),
    )


@router.get("/dashboard", response_model=DashboardResponse)
async def dashboard(admin: AdminUser, service: Service):
    return await service.repo.dashboard()


@router.get("/users", response_model=list[AdminUserResponse])
async def users(
    admin: AdminUser,
    service: Service,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: str | None = None,
):
    return await service.repo.users((page - 1) * page_size, page_size, q)


@router.get("/reports", response_model=list[ReportResponse])
async def reports(
    admin: AdminUser,
    service: Service,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    report_status: str | None = Query(default=None, alias="status"),
):
    return await service.repo.reports((page - 1) * page_size, page_size, report_status)


@router.get("/groups", response_model=list[AdminGroupResponse])
async def groups(
    admin: AdminUser,
    service: Service,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: str | None = None,
):
    return await service.repo.groups((page - 1) * page_size, page_size, q)


@router.patch("/suspend-user", response_model=AdminUserResponse)
async def suspend(
    body: UserActionRequest, request: Request, admin: AdminUser, service: Service
):
    ip, agent = _request_info(request)
    return await service.suspend(
        admin, body.user_id, body.reason, body.suspended_until, ip, agent
    )


@router.patch("/unsuspend-user", response_model=AdminUserResponse)
async def unsuspend(
    body: UserActionRequest, request: Request, admin: AdminUser, service: Service
):
    ip, agent = _request_info(request)
    return await service.unsuspend(admin, body.user_id, ip, agent)


@router.delete("/delete-user", response_model=AdminUserResponse)
async def delete_user(
    body: UserActionRequest, request: Request, admin: AdminUser, service: Service
):
    ip, agent = _request_info(request)
    return await service.delete(admin, body.user_id, body.reason, ip, agent)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
async def audit_logs(
    admin: AdminUser,
    service: Service,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    action: str | None = None,
):
    return await service.repo.audit_logs((page - 1) * page_size, page_size, action)


@router.get("/analytics", response_model=AnalyticsResponse)
async def analytics(admin: AdminUser, service: Service):
    return await service.repo.analytics()


@router.patch("/user-role", response_model=AdminUserResponse)
async def user_role(
    body: UserRoleRequest, request: Request, admin: AdminUser, service: Service
):
    ip, agent = _request_info(request)
    return await service.set_role(admin, body.user_id, body.role, ip, agent)
