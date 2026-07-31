"""Status (Stories) business logic."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.media.models import MediaFile
from app.media.services import MediaService
from app.notifications.models import NotificationType
from app.notifications.services import NotificationService
from app.status.models import (
    Status,
    StatusMedia,
    StatusMediaType,
    StatusVisibility,
)
from app.status.repository import StatusRepository
from app.status.schemas import (
    StatusAuthorGroupResponse,
    StatusAuthorResponse,
    StatusCreateRequest,
    StatusReplyResponse,
    StatusResponse,
    StatusViewerResponse,
)
from app.users.models import User
from app.utils.cloudinary import MediaType
from app.websocket.connection_manager import manager
from app.websocket.schemas import WebSocketEvent

logger = get_logger(__name__)

STATUS_TTL = timedelta(hours=24)


class StatusService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = StatusRepository(session)
        self.media_service = MediaService(session)
        self.notifications = NotificationService(session)

    def _author_payload(self, user: User) -> StatusAuthorResponse:
        profile = user.profile
        return StatusAuthorResponse(
            id=user.id,
            username=user.username,
            display_name=profile.display_name if profile else None,
            avatar_url=profile.avatar_url if profile else None,
        )

    async def _can_view(self, status: Status, viewer: User) -> bool:
        if status.user_id == viewer.id:
            return True
        if status.expires_at <= datetime.now(UTC):
            return False
        if status.archived_at is not None and status.user_id != viewer.id:
            return False
        if await self.repo.is_blocked_either(viewer.id, status.user_id):
            return False
        if await self.repo.are_friends(viewer.id, status.user_id):
            return True
        if status.visibility == StatusVisibility.FRIENDS_AND_GROUPS:
            return await self.repo.share_group(viewer.id, status.user_id)
        return False

    async def _require_viewable(self, status_id: UUID, viewer: User) -> Status:
        status = await self.repo.get(status_id)
        if status is None or status.expires_at <= datetime.now(UTC):
            raise NotFoundError("Status not found")
        if status.archived_at is not None and status.user_id != viewer.id:
            raise NotFoundError("Status not found")
        if not await self._can_view(status, viewer):
            raise ForbiddenError("You are not allowed to view this status")
        return status

    async def _allowed_recipient_ids(self, status: Status) -> set[UUID]:
        recipients: set[UUID] = {status.user_id}
        friends = await self.repo.friend_ids(status.user_id)
        recipients |= friends
        if status.visibility == StatusVisibility.FRIENDS_AND_GROUPS:
            recipients |= await self.repo.shared_group_peer_ids(status.user_id)
        # Drop blocked users
        filtered: set[UUID] = set()
        for user_id in recipients:
            if user_id == status.user_id:
                filtered.add(user_id)
                continue
            if not await self.repo.is_blocked_either(status.user_id, user_id):
                filtered.add(user_id)
        return filtered

    async def _broadcast(
        self,
        event_type: str,
        status: Status,
        *,
        sender_id: UUID,
        payload: dict[str, Any] | None = None,
    ) -> None:
        body = {
            "status_id": str(status.id),
            "author_id": str(status.user_id),
            **(payload or {}),
        }
        event = WebSocketEvent(
            type=event_type,
            sender_id=sender_id,
            room=f"status:{status.id}",
            payload=body,
        )
        for user_id in await self._allowed_recipient_ids(status):
            await manager.send_to_user(user_id, event)

    @staticmethod
    def _actor_data(user: User) -> dict[str, Any]:
        profile = user.profile
        return {
            "actor_username": user.username,
            "actor_display_name": profile.display_name if profile else None,
            "actor_avatar_url": profile.avatar_url if profile else None,
        }

    @staticmethod
    def _display_name(user: User) -> str:
        profile = user.profile
        return (profile.display_name if profile else None) or user.username

    async def _to_response(
        self,
        status: Status,
        viewer: User,
        *,
        muted_ids: set[UUID] | None = None,
    ) -> StatusResponse:
        muted = muted_ids if muted_ids is not None else await self.repo.muted_author_ids(viewer.id)
        viewer_row = next(
            (v for v in status.viewers if v.viewer_id == viewer.id),
            None,
        )
        liked_by_me = any(r.user_id == viewer.id for r in status.reactions)
        return StatusResponse(
            id=status.id,
            author=self._author_payload(status.author),
            kind=status.media_type,
            media_type=status.media_type,
            text=status.text,
            media_url=status.media_url,
            thumbnail_url=status.thumbnail_url,
            caption=status.caption,
            emoji=status.emoji,
            background_color=status.background_color,
            visibility=status.visibility,
            created_at=status.created_at,
            expires_at=status.expires_at,
            viewed_at=viewer_row.viewed_at if viewer_row else None,
            viewer_count=len(status.viewers),
            like_count=len(status.reactions),
            reply_count=len(status.replies),
            liked_by_me=liked_by_me,
            is_muted=status.user_id in muted,
            is_own=status.user_id == viewer.id,
        )

    async def create(
        self,
        user: User,
        body: StatusCreateRequest,
        *,
        file: UploadFile | None = None,
    ) -> StatusResponse:
        media_type = body.media_type
        media_url = body.media_url
        thumbnail_url = body.thumbnail_url
        media_file: MediaFile | None = None
        has_file = file is not None and bool(file.filename)

        if media_type == StatusMediaType.TEXT and not has_file and body.media_id is None:
            if not (body.text and body.text.strip()):
                raise ValidationError("Text status requires non-empty text")
        elif not has_file and body.media_id is None and not media_url:
            raise ValidationError("Media status requires a file, media_id, or media_url")

        if has_file:
            cloudinary_type = {
                StatusMediaType.IMAGE: MediaType.IMAGE,
                StatusMediaType.VIDEO: MediaType.VIDEO,
                StatusMediaType.VOICE: MediaType.VOICE,
            }.get(media_type)
            if cloudinary_type is None:
                # Default image if kind was text but a file was provided
                if media_type == StatusMediaType.TEXT:
                    media_type = StatusMediaType.IMAGE
                    cloudinary_type = MediaType.IMAGE
                else:
                    raise ValidationError(
                        "File upload is only supported for image, video, or voice"
                    )
            media_file = await self.media_service.upload(
                file=file, media_type=cloudinary_type, user=user
            )
            media_url = media_file.url
            thumbnail_url = media_file.url if media_type == StatusMediaType.IMAGE else thumbnail_url
        elif body.media_id is not None:
            media_file = await self.media_service.get(file_id=body.media_id, user=user)
            media_url = media_file.url
            if media_type == StatusMediaType.TEXT:
                try:
                    media_type = StatusMediaType(media_file.kind.value)
                except ValueError:
                    media_type = StatusMediaType.IMAGE

        now = datetime.now(UTC)
        status = Status(
            user_id=user.id,
            caption=(body.caption or "").strip() or None,
            text=(body.text or "").strip() or None,
            emoji=(body.emoji or "").strip() or None,
            background_color=(body.background_color or "").strip() or None,
            media_type=media_type,
            media_url=media_url,
            thumbnail_url=thumbnail_url,
            media_id=media_file.id if media_file else body.media_id,
            visibility=body.visibility,
            expires_at=now + STATUS_TTL,
        )
        await self.repo.create(status)
        if media_url:
            await self.repo.add_media(
                StatusMedia(
                    status_id=status.id,
                    media_type=media_type,
                    url=media_url,
                    thumbnail_url=thumbnail_url,
                    media_file_id=media_file.id if media_file else None,
                    sort_order=0,
                )
            )
        await self.session.commit()
        status = await self.repo.get(status.id)
        assert status is not None
        # Reload author with profile
        status.author = user
        if user.profile is None:
            refreshed = await self.repo.get_user(user.id)
            if refreshed:
                status.author = refreshed

        logger.info("status_created", status_id=str(status.id), user_id=str(user.id))
        await self._broadcast("status_created", status, sender_id=user.id)
        return await self._to_response(status, user)

    async def my_statuses(self, user: User) -> list[StatusResponse]:
        now = datetime.now(UTC)
        rows = await self.repo.list_by_user(user.id, now=now, include_archived=False)
        muted = await self.repo.muted_author_ids(user.id)
        return [await self._to_response(row, user, muted_ids=muted) for row in rows]

    async def feed(self, user: User) -> list[StatusAuthorGroupResponse]:
        now = datetime.now(UTC)
        friends = await self.repo.friend_ids(user.id)
        group_peers = await self.repo.shared_group_peer_ids(user.id)
        muted = await self.repo.muted_author_ids(user.id)

        # Candidate authors (never public)
        author_ids = set(friends) | set(group_peers)
        author_ids.discard(user.id)

        # Remove blocked
        visible_authors: set[UUID] = set()
        for author_id in author_ids:
            if not await self.repo.is_blocked_either(user.id, author_id):
                visible_authors.add(author_id)

        statuses = await self.repo.list_feed_statuses(visible_authors, now=now)
        # Filter by visibility + friendship/group rules
        by_author: dict[UUID, list[Status]] = {}
        for status in statuses:
            if status.user_id in friends:
                by_author.setdefault(status.user_id, []).append(status)
                continue
            if (
                status.visibility == StatusVisibility.FRIENDS_AND_GROUPS
                and status.user_id in group_peers
            ):
                by_author.setdefault(status.user_id, []).append(status)

        groups: list[StatusAuthorGroupResponse] = []
        for author_id, items in by_author.items():
            items_sorted = sorted(items, key=lambda s: s.created_at, reverse=True)
            responses = [
                await self._to_response(item, user, muted_ids=muted) for item in items_sorted
            ]
            unseen = sum(1 for item in responses if item.viewed_at is None)
            if author_id in muted:
                section = "muted"
            elif unseen == 0:
                section = "viewed"
            else:
                section = "recent"
            groups.append(
                StatusAuthorGroupResponse(
                    author=responses[0].author,
                    statuses=responses,
                    section=section,
                    unseen_count=unseen,
                    latest_at=responses[0].created_at,
                )
            )

        groups.sort(key=lambda g: g.latest_at, reverse=True)
        # Prefer recent, then viewed, muted last
        order = {"recent": 0, "viewed": 1, "muted": 2}
        groups.sort(key=lambda g: (order.get(g.section, 9), -g.latest_at.timestamp()))
        return groups

    async def get(self, status_id: UUID, user: User) -> StatusResponse:
        status = await self._require_viewable(status_id, user)
        return await self._to_response(status, user)

    async def delete(self, status_id: UUID, user: User) -> None:
        status = await self.repo.get(status_id, lock=True)
        if status is None or status.expires_at <= datetime.now(UTC):
            raise NotFoundError("Status not found")
        if status.user_id != user.id:
            raise ForbiddenError("Only the owner can delete this status")
        await self._broadcast("status_deleted", status, sender_id=user.id)
        await self.repo.delete(status)
        await self.session.commit()
        logger.info("status_deleted", status_id=str(status_id), user_id=str(user.id))

    async def archive(self, status_id: UUID, user: User) -> StatusResponse:
        status = await self.repo.get(status_id, lock=True)
        if status is None or status.expires_at <= datetime.now(UTC):
            raise NotFoundError("Status not found")
        if status.user_id != user.id:
            raise ForbiddenError("Only the owner can archive this status")
        status.archived_at = datetime.now(UTC)
        await self.session.commit()
        status = await self.repo.get(status_id)
        assert status is not None
        await self._broadcast("status_updated", status, sender_id=user.id, payload={"archived": True})
        return await self._to_response(status, user)

    async def mark_viewed(self, status_id: UUID, user: User) -> None:
        status = await self._require_viewable(status_id, user)
        if status.user_id == user.id:
            return
        await self.repo.upsert_viewer(status.id, user.id)
        await self.session.commit()
        await self._broadcast(
            "status_viewed",
            status,
            sender_id=user.id,
            payload={"viewer_id": str(user.id)},
        )
        await self.notifications.notify(
            status.user_id,
            type=NotificationType.STATUS,
            title=f"{self._display_name(user)} viewed your Status",
            actor_id=user.id,
            data={"status_id": str(status.id), **self._actor_data(user)},
        )

    async def react(self, status_id: UUID, user: User, emoji: str) -> StatusResponse:
        status = await self._require_viewable(status_id, user)
        if status.user_id == user.id:
            raise ValidationError("You cannot react to your own status")
        cleaned = emoji.strip()
        if not cleaned:
            raise ValidationError("Emoji is required")
        await self.repo.upsert_reaction(status.id, user.id, cleaned)
        await self.session.commit()
        status = await self.repo.get(status.id)
        assert status is not None
        await self._broadcast(
            "status_reacted",
            status,
            sender_id=user.id,
            payload={"emoji": cleaned, "user_id": str(user.id)},
        )
        await self.notifications.notify(
            status.user_id,
            type=NotificationType.STATUS,
            title=f"{self._display_name(user)} reacted to your Status",
            body=cleaned,
            actor_id=user.id,
            data={"status_id": str(status.id), "emoji": cleaned, **self._actor_data(user)},
        )
        return await self._to_response(status, user)

    async def unreact(self, status_id: UUID, user: User) -> StatusResponse:
        status = await self._require_viewable(status_id, user)
        await self.repo.delete_reaction(status.id, user.id)
        await self.session.commit()
        status = await self.repo.get(status.id)
        assert status is not None
        await self._broadcast(
            "status_reacted",
            status,
            sender_id=user.id,
            payload={"emoji": None, "user_id": str(user.id), "removed": True},
        )
        return await self._to_response(status, user)

    async def reply(self, status_id: UUID, user: User, message: str) -> StatusReplyResponse:
        status = await self._require_viewable(status_id, user)
        cleaned = message.strip()
        if not cleaned:
            raise ValidationError("Reply message is required")
        reply = await self.repo.create_reply(status.id, user.id, cleaned)
        # Ensure viewer row exists when someone replies
        if status.user_id != user.id:
            await self.repo.upsert_viewer(status.id, user.id)
        await self.session.commit()
        reply = await self.repo.get_reply(reply.id)
        assert reply is not None
        await self._broadcast(
            "status_replied",
            status,
            sender_id=user.id,
            payload={"reply_id": str(reply.id), "message": cleaned},
        )
        if status.user_id != user.id:
            await self.notifications.notify(
                status.user_id,
                type=NotificationType.STATUS,
                title=f"{self._display_name(user)} replied to your Status",
                body=cleaned,
                actor_id=user.id,
                data={
                    "status_id": str(status.id),
                    "reply_id": str(reply.id),
                    **self._actor_data(user),
                },
            )
        return StatusReplyResponse(
            id=reply.id,
            author=self._author_payload(reply.sender),
            text=reply.message,
            created_at=reply.created_at,
        )

    async def viewers(self, status_id: UUID, user: User) -> list[StatusViewerResponse]:
        status = await self.repo.get(status_id)
        if status is None or status.expires_at <= datetime.now(UTC):
            raise NotFoundError("Status not found")
        if status.user_id != user.id:
            raise ForbiddenError("Only the owner can see status viewers")
        rows = await self.repo.list_viewers(status.id)
        liked_ids = await self.repo.reaction_user_ids(status.id)
        replied_ids = await self.repo.reply_sender_ids(status.id)
        return [
            StatusViewerResponse(
                user=self._author_payload(row.viewer),
                viewed_at=row.viewed_at,
                liked=row.viewer_id in liked_ids,
                replied=row.viewer_id in replied_ids,
            )
            for row in rows
        ]

    async def mute(self, user: User, author_id: UUID) -> None:
        if author_id == user.id:
            raise ValidationError("You cannot mute yourself")
        await self.repo.set_mute(user.id, author_id, muted=True)
        await self.session.commit()

    async def unmute(self, user: User, author_id: UUID) -> None:
        await self.repo.set_mute(user.id, author_id, muted=False)
        await self.session.commit()
