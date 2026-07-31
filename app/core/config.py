"""Centralized application configuration via Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Chatter"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    public_base_url: str = "http://localhost:8000"
    local_upload_dir: str = "uploads"

    # Security
    secret_key: str
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    # Database
    database_url: str

    # Redis
    redis_url: str
    redis_readonly_url: str | None = None

    # Cloudinary
    cloudinary_cloud_name: str
    cloudinary_api_key: str
    cloudinary_api_secret: str

    # OTP
    otp_length: int = 6
    otp_expiry_minutes: int = 10
    max_otp_attempts: int = 5

    # Live location
    live_location_update_interval: int = 5
    live_location_max_duration_minutes: int = 480

    # File upload
    max_upload_size_mb: int = 25

    # WebSocket
    ws_url: str = "ws://localhost:8000/ws"
    ws_heartbeat_interval: int = 30

    # CORS
    backend_cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    # Logging
    log_level: str = "INFO"

    # Groq
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_whisper_model: str = ""

    # OpenAI Images
    openai_api_key: str = ""
    openai_image_model: str = "gpt-image-1.5"
    openai_image_timeout_seconds: float = 90.0
    openai_image_max_retries: int = 3

    # WebRTC / Calls
    stun_servers: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["stun:stun.l.google.com:19302"]
    )
    turn_url: str = ""
    turn_username: str = ""
    turn_password: str = ""
    call_ring_timeout_seconds: int = 30
    max_call_duration_seconds: int = 3600

    # Rate limiting
    rate_limit_requests: int = 100
    rate_limit_window_seconds: int = 60

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            if not value.strip():
                return ["http://localhost:3000"]
            if value.startswith("["):
                import json

                return json.loads(value)
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("stun_servers", mode="before")
    @classmethod
    def parse_stun_servers(cls, value: Any) -> list[str]:
        if value is None:
            return ["stun:stun.l.google.com:19302"]
        if isinstance(value, str):
            if not value.strip():
                return ["stun:stun.l.google.com:19302"]
            if value.startswith("["):
                import json

                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @staticmethod
    def _strip_libpq_ssl_params(url: str) -> str:
        """Remove libpq SSL query params unsupported by asyncpg."""
        from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

        parsed = urlparse(url)
        query = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if k.lower() not in {"sslmode", "channel_binding"}
        ]
        return urlunparse(parsed._replace(query=urlencode(query)))

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        return self._strip_libpq_ssl_params(url)

    @property
    def sync_database_url(self) -> str:
        url = self.database_url
        if "+asyncpg" in url:
            return url.replace("postgresql+asyncpg://", "postgresql://", 1)
        return url

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
