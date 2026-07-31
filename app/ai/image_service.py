"""OpenAI Images API generation with local persistence."""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from uuid import uuid4

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)
from openai import RateLimitError as OpenAIRateLimitError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError, ValidationError
from app.core.logging import get_logger

logger = get_logger(__name__)

_RETRYABLE = (APIConnectionError, APITimeoutError, OpenAIRateLimitError)

# Closest supported sizes for gpt-image-1 / gpt-image-1.5.
_SUPPORTED_SIZES: tuple[tuple[int, int], ...] = (
    (1024, 1024),
    (1536, 1024),
    (1024, 1536),
)


class OpenAIImageService:
    """Generate images via OpenAI and save them under uploads/ai-images/."""

    def __init__(self) -> None:
        self._client: AsyncOpenAI | None = None
        if settings.openai_api_key:
            self._client = AsyncOpenAI(
                api_key=settings.openai_api_key,
                timeout=settings.openai_image_timeout_seconds,
                max_retries=0,
            )

    @property
    def output_dir(self) -> Path:
        return Path(settings.local_upload_dir).resolve() / "ai-images"

    def _require_client(self) -> AsyncOpenAI:
        if self._client is None:
            raise ServiceUnavailableError(
                "Image generation is unavailable because OPENAI_API_KEY is not configured"
            )
        return self._client

    @staticmethod
    def resolve_size(width: int, height: int) -> str:
        best = min(
            _SUPPORTED_SIZES,
            key=lambda size: abs(size[0] - width) + abs(size[1] - height),
        )
        return f"{best[0]}x{best[1]}"

    async def generate(self, prompt: str, width: int, height: int) -> dict[str, object]:
        client = self._require_client()
        size = self.resolve_size(width, height)
        logger.info(
            "openai_image_generate_start",
            model=settings.openai_image_model,
            size=size,
            requested_width=width,
            requested_height=height,
            prompt_length=len(prompt),
        )

        try:
            response = None
            async for attempt in AsyncRetrying(
                reraise=True,
                stop=stop_after_attempt(settings.openai_image_max_retries),
                wait=wait_exponential_jitter(initial=1, max=8),
                retry=retry_if_exception_type(_RETRYABLE),
            ):
                with attempt:
                    attempt_number = attempt.retry_state.attempt_number
                    if attempt_number > 1:
                        logger.warning(
                            "openai_image_retry",
                            attempt=attempt_number,
                            max_attempts=settings.openai_image_max_retries,
                        )
                    response = await client.images.generate(
                        model=settings.openai_image_model,
                        prompt=prompt,
                        size=size,  # type: ignore[arg-type]
                        n=1,
                        output_format="png",
                    )
        except APITimeoutError as exc:
            logger.error("openai_image_timeout", error=str(exc))
            raise ServiceUnavailableError("OpenAI image generation timed out") from exc
        except OpenAIRateLimitError as exc:
            logger.warning("openai_image_rate_limited", error=str(exc))
            raise ServiceUnavailableError(
                "OpenAI image generation is temporarily rate limited"
            ) from exc
        except APIConnectionError as exc:
            logger.error("openai_image_connection_error", error=str(exc))
            raise ServiceUnavailableError("Unable to reach OpenAI Images API") from exc
        except APIStatusError as exc:
            logger.error(
                "openai_image_api_error",
                status_code=exc.status_code,
                error=str(exc),
            )
            if exc.status_code in {400, 422}:
                raise ValidationError(
                    "Image generation request was rejected by OpenAI",
                    details=str(exc),
                ) from exc
            raise ServiceUnavailableError(
                "OpenAI image generation failed",
                details=str(exc),
            ) from exc

        if response is None or not response.data:
            raise ServiceUnavailableError("OpenAI returned an empty image response")

        b64_payload = response.data[0].b64_json
        if not b64_payload:
            raise ServiceUnavailableError("OpenAI returned an empty image payload")

        try:
            image_bytes = base64.b64decode(b64_payload, validate=True)
        except Exception as exc:
            raise ServiceUnavailableError("OpenAI returned an invalid image payload") from exc

        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ServiceUnavailableError("OpenAI returned a non-PNG image payload")

        filename = f"{uuid4().hex}.png"
        destination = self.output_dir / filename
        await asyncio.to_thread(self.output_dir.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(destination.write_bytes, image_bytes)

        image_url = f"/uploads/ai-images/{filename}"
        logger.info(
            "openai_image_generate_success",
            image_url=image_url,
            bytes=len(image_bytes),
            size=size,
        )
        return {"success": True, "image_url": image_url}
