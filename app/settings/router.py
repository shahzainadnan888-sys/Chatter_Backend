"""User settings API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import CurrentUser
from app.settings.dependencies import get_settings_service
from app.settings.schemas import (
    NotificationSettingsUpdate,
    PrivacySettingsUpdate,
    SecuritySettingsUpdate,
    SettingsResponse,
    SettingsUpdate,
    ThemeSettingsUpdate,
)
from app.settings.services import SettingsService

router = APIRouter(prefix="/settings", tags=["Settings"])
Service = Annotated[SettingsService, Depends(get_settings_service)]


@router.get("/", response_model=SettingsResponse)
async def get_settings(current_user: CurrentUser, service: Service):
    return await service.get(current_user.id)


@router.patch("/", response_model=SettingsResponse)
async def update_settings(body: SettingsUpdate, current_user: CurrentUser, service: Service):
    return await service.update(current_user.id, body)


@router.patch("/privacy", response_model=SettingsResponse)
async def update_privacy(
    body: PrivacySettingsUpdate, current_user: CurrentUser, service: Service
):
    return await service.update(current_user.id, body)


@router.patch("/theme", response_model=SettingsResponse)
async def update_theme(body: ThemeSettingsUpdate, current_user: CurrentUser, service: Service):
    return await service.update(current_user.id, body)


@router.patch("/notifications", response_model=SettingsResponse)
async def update_notifications(
    body: NotificationSettingsUpdate, current_user: CurrentUser, service: Service
):
    return await service.update(current_user.id, body)


@router.patch("/security", response_model=SettingsResponse)
async def update_security(
    body: SecuritySettingsUpdate, current_user: CurrentUser, service: Service
):
    return await service.update(current_user.id, body)
