"""AI dependencies."""

from functools import lru_cache

from app.ai.image_service import OpenAIImageService
from app.ai.services import AIService


@lru_cache
def get_ai_service() -> AIService:
    return AIService()


@lru_cache
def get_image_service() -> OpenAIImageService:
    return OpenAIImageService()
