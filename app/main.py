"""Chatter FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from fastapi.staticfiles import StaticFiles

import app.database.models  # register ORM mappers
from app.admin.router import router as admin_router
from app.ai.router import router as ai_router
from app.auth.router import router as auth_router
from app.calls.router import router as calls_router
from app.chats.router import router as chats_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.core.middleware import RateLimitMiddleware, RequestContextMiddleware
from app.database.redis import close_redis, get_redis, init_redis
from app.database.session import dispose_engine, engine
from app.groups.router import router as groups_router
from app.location.router import router as location_router
from app.media.router import router as media_router
from app.messages.router import router as messages_router
from app.notifications.router import router as notifications_router
from app.presence.router import router as presence_router
from app.profiles.router import router as profiles_router
from app.search.router import router as search_router
from app.servers.router import router as servers_router
from app.settings.router import router as settings_router
from app.status.router import router as status_router
from app.users.router import router as users_router
from app.websocket.router import router as websocket_router

logger = get_logger(__name__)


def _ensure_upload_dirs() -> Path:
    upload_root = Path(settings.local_upload_dir).resolve()
    (upload_root / "ai-images").mkdir(parents=True, exist_ok=True)
    (upload_root / "avatars").mkdir(parents=True, exist_ok=True)
    return upload_root


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    logger.info("starting_application", env=settings.app_env, app=settings.app_name)
    _ensure_upload_dirs()
    await init_redis()
    try:
        yield
    finally:
        logger.info("shutting_down_application")
        await close_redis()
        await dispose_engine()


app = FastAPI(
    title=settings.app_name,
    description="Production-ready messaging backend for the Chatter desktop application.",
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(RateLimitMiddleware)
# CORS must be outermost so even early rate-limit responses include ACAO headers.
# Otherwise browsers treat 429 as a generic network/CORS failure.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_exception_handlers(app)

api_routers = (
    auth_router,
    users_router,
    profiles_router,
    chats_router,
    messages_router,
    media_router,
    groups_router,
    calls_router,
    ai_router,
    status_router,
    servers_router,
    search_router,
    notifications_router,
    presence_router,
    location_router,
    settings_router,
    admin_router,
)

for api_router in api_routers:
    app.include_router(api_router, prefix=settings.api_v1_prefix)

app.include_router(websocket_router)

upload_root = _ensure_upload_dirs()
app.mount("/uploads", StaticFiles(directory=str(upload_root)), name="uploads")


@app.get("/health", tags=["Health"], summary="Liveness probe")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/ready", tags=["Health"], summary="Readiness probe")
async def ready() -> dict[str, str]:
    # Database
    from sqlalchemy import text

    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))

    # Redis
    await get_redis().ping()

    return {"status": "ready", "database": "ok", "redis": "ok"}
