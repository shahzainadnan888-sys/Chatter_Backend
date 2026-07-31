"""Search API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import CurrentUser
from app.search.dependencies import get_search_service
from app.search.schemas import (
    FileSearchResult,
    GroupSearchResult,
    MessageSearchResult,
    UserSearchResult,
)
from app.search.services import SearchService

router = APIRouter(prefix="/search", tags=["Search"])
Service = Annotated[SearchService, Depends(get_search_service)]
SearchQuery = Annotated[str, Query(min_length=1, max_length=200)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/users", response_model=list[UserSearchResult])
async def users(current_user: CurrentUser, service: Service, q: SearchQuery, limit: Limit = 20):
    rows = await service.users(q, current_user.id, limit)
    return [
        UserSearchResult(
            id=row.id,
            username=row.username,
            display_name=row.profile.display_name if row.profile else None,
            avatar_url=row.profile.avatar_url if row.profile else None,
        )
        for row in rows
    ]


@router.get("/groups", response_model=list[GroupSearchResult])
async def groups(current_user: CurrentUser, service: Service, q: SearchQuery, limit: Limit = 20):
    rows = await service.groups(q, current_user.id, limit)
    return [
        GroupSearchResult(
            id=row.id,
            name=row.name,
            description=row.description,
            avatar_url=row.avatar_url,
            member_count=row.member_count,
            visibility=row.visibility.value,
        )
        for row in rows
    ]


@router.get("/messages", response_model=list[MessageSearchResult])
async def messages(current_user: CurrentUser, service: Service, q: SearchQuery, limit: Limit = 50):
    return await service.messages(q, current_user.id, limit)


@router.get("/files", response_model=list[FileSearchResult])
async def files(current_user: CurrentUser, service: Service, q: SearchQuery, limit: Limit = 50):
    rows = await service.files(q, current_user.id, limit)
    return [
        FileSearchResult(
            id=row.id,
            chat_id=row.chat_id,
            uploader_id=row.uploader_id,
            filename=row.original_filename,
            url=row.url,
            content_type=row.content_type,
            bytes=row.bytes,
            created_at=row.created_at,
        )
        for row in rows
    ]
