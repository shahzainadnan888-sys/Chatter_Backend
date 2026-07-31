"""Groq-backed AI services."""

import json
from typing import Any

from fastapi import UploadFile
from groq import APIError, AsyncGroq

from app.ai.schemas import SemanticMatch
from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError, ValidationError


class AIService:
    def __init__(self) -> None:
        self.client = AsyncGroq(api_key=settings.groq_api_key) if settings.groq_api_key else None

    def _require_client(self) -> AsyncGroq:
        if self.client is None:
            raise ServiceUnavailableError("AI is unavailable because GROQ_API_KEY is not configured")
        return self.client

    async def _complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        client = self._require_client()
        kwargs: dict[str, Any] = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            response = await client.chat.completions.create(
                model=settings.groq_model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0.2,
                **kwargs,
            )
        except APIError as exc:
            raise ServiceUnavailableError("Groq AI request failed", details=str(exc)) from exc
        content = response.choices[0].message.content
        if not content:
            raise ServiceUnavailableError("Groq returned an empty response")
        return content.strip()

    async def speech_to_text(self, audio: UploadFile) -> dict[str, Any]:
        if not settings.groq_api_key:
            raise ServiceUnavailableError("AI is unavailable because GROQ_API_KEY is not configured")
        whisper_model = getattr(settings, "groq_whisper_model", "")
        if not whisper_model:
            return {
                "available": False,
                "message": "Speech-to-text requires GROQ_WHISPER_MODEL configuration",
                "source": "configuration",
            }
        content = await audio.read(settings.max_upload_size_bytes + 1)
        if len(content) > settings.max_upload_size_bytes:
            raise ValidationError("Audio file exceeds the configured upload limit")
        if not content:
            raise ValidationError("Audio file is empty")
        try:
            result = await self._require_client().audio.transcriptions.create(
                file=(audio.filename or "audio", content),
                model=whisper_model,
                response_format="verbose_json",
            )
        except APIError as exc:
            raise ServiceUnavailableError("Groq speech-to-text request failed", details=str(exc)) from exc
        return {
            "available": True,
            "text": result.text,
            "language": getattr(result, "language", None),
            "source": "groq",
        }

    async def suggest_replies(
        self, messages: list[str], count: int, tone: str
    ) -> list[str]:
        content = await self._complete(
            "Return only JSON with a 'replies' array. Write concise, distinct chat replies.",
            f"Conversation:\n{'\n'.join(messages)}\nCreate {count} {tone} replies.",
            json_mode=True,
        )
        try:
            replies = json.loads(content)["replies"]
            return [str(reply) for reply in replies[:count]]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ServiceUnavailableError("Groq returned an invalid replies response") from exc

    async def rewrite(self, text: str, tone: str) -> str:
        return await self._complete(
            "Rewrite the user's text without adding facts. Return only the rewritten text.",
            f"Tone: {tone}\n\n{text}",
        )

    async def translate(self, text: str, target_language: str) -> str:
        return await self._complete(
            "Translate accurately, preserving formatting. Return only the translation.",
            f"Target language: {target_language}\n\n{text}",
        )

    async def summarize(self, messages: list[str], max_words: int) -> str:
        return await self._complete(
            "Summarize the chat faithfully, including decisions and action items.",
            f"Use at most {max_words} words:\n\n" + "\n".join(messages),
        )

    async def semantic_search(
        self, query: str, texts: list[str], limit: int
    ) -> list[SemanticMatch]:
        numbered = "\n".join(f"{index}: {text}" for index, text in enumerate(texts))
        content = await self._complete(
            "Rank supplied texts by semantic relevance. Return JSON with a 'matches' array "
            "of objects containing index and relevance (0 to 1). Never invent indexes.",
            f"Query: {query}\n\nTexts:\n{numbered}\n\nReturn at most {limit} matches.",
            json_mode=True,
        )
        try:
            raw_matches = json.loads(content)["matches"]
            matches = []
            for item in raw_matches:
                index = int(item["index"])
                if 0 <= index < len(texts):
                    matches.append(
                        SemanticMatch(
                            index=index,
                            text=texts[index],
                            relevance=max(0.0, min(1.0, float(item["relevance"]))),
                        )
                    )
            return matches[:limit]
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ServiceUnavailableError("Groq returned an invalid search response") from exc
