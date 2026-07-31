"""AI request and response schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class SuggestRepliesRequest(BaseModel):
    messages: list[str] = Field(min_length=1, max_length=50)
    count: int = Field(default=3, ge=1, le=8)
    tone: str = Field(default="natural", max_length=50)


class RewriteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    tone: str = Field(default="clear and natural", max_length=100)


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    target_language: str = Field(min_length=2, max_length=50)


class SummarizeRequest(BaseModel):
    messages: list[str] = Field(min_length=1, max_length=500)
    max_words: int = Field(default=150, ge=25, le=500)


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1_000)
    texts: list[str] = Field(min_length=1, max_length=200)
    limit: int = Field(default=10, ge=1, le=50)


class TextResult(BaseModel):
    result: str


class SuggestedRepliesResponse(BaseModel):
    replies: list[str]


class SemanticMatch(BaseModel):
    index: int
    text: str
    relevance: float = Field(ge=0, le=1)


class SemanticSearchResponse(BaseModel):
    matches: list[SemanticMatch]


class SpeechToTextResponse(BaseModel):
    available: bool
    text: str | None = None
    language: str | None = None
    message: str | None = None
    source: Literal["groq", "configuration"] = "groq"


class ImageGenerationRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4_000)
    width: int = Field(default=1024, ge=256, le=2048)
    height: int = Field(default=1024, ge=256, le=2048)


class ImageGenerationResponse(BaseModel):
    success: bool = True
    image_url: str
