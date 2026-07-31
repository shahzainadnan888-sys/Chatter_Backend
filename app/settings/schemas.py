"""User settings schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class ThemeSettingsUpdate(BaseModel):
    theme: Literal["light", "dark", "system"] | None = None
    language: str | None = None


class PrivacySettingsUpdate(BaseModel):
    show_last_seen: bool | None = None
    show_online_status: bool | None = None
    show_read_receipts: bool | None = None
    show_profile_photo: Literal["everyone", "contacts", "nobody"] | None = None
    who_can_message: Literal["everyone", "contacts", "nobody"] | None = None
    who_can_add_to_groups: Literal["everyone", "contacts", "nobody"] | None = None


class NotificationSettingsUpdate(BaseModel):
    notifications_enabled: bool | None = None
    message_notifications: bool | None = None
    group_notifications: bool | None = None
    call_notifications: bool | None = None
    mention_notifications: bool | None = None
    notification_sound: bool | None = None


class SecuritySettingsUpdate(BaseModel):
    two_factor_enabled: bool | None = None
    login_alerts: bool | None = None


class SettingsUpdate(
    ThemeSettingsUpdate,
    PrivacySettingsUpdate,
    NotificationSettingsUpdate,
    SecuritySettingsUpdate,
):
    extra: dict | None = None


class SettingsResponse(SettingsUpdate):
    model_config = ConfigDict(from_attributes=True)

    theme: str
    language: str
    show_last_seen: bool
    show_online_status: bool
    show_read_receipts: bool
    show_profile_photo: str
    who_can_message: str
    who_can_add_to_groups: str
    notifications_enabled: bool
    message_notifications: bool
    group_notifications: bool
    call_notifications: bool
    mention_notifications: bool
    notification_sound: bool
    two_factor_enabled: bool
    login_alerts: bool
