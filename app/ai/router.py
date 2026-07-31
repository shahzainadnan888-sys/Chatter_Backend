"""AI API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile

from app.ai.dependencies import get_ai_service, get_image_service
from app.ai.image_service import OpenAIImageService
from app.ai.schemas import (
    ImageGenerationRequest,
    ImageGenerationResponse,
    RewriteRequest,
    SemanticSearchRequest,
    SemanticSearchResponse,
    SpeechToTextResponse,
    SuggestedRepliesResponse,
    SuggestRepliesRequest,
    SummarizeRequest,
    TextResult,
    TranslateRequest,
)
from app.ai.services import AIService
from app.core.dependencies import CurrentUser

router = APIRouter(prefix="/ai", tags=["AI"])
Service = Annotated[AIService, Depends(get_ai_service)]
ImageService = Annotated[OpenAIImageService, Depends(get_image_service)]


@router.post("/image", response_model=ImageGenerationResponse)
async def generate_image(
    body: ImageGenerationRequest,
    current_user: CurrentUser,
    image_service: ImageService,
) -> ImageGenerationResponse:
    result = await image_service.generate(body.prompt, body.width, body.height)
    return ImageGenerationResponse(**result)


@router.post("/speech-to-text", response_model=SpeechToTextResponse)
async def speech_to_text(
    current_user: CurrentUser,
    service: Service,
    audio: Annotated[UploadFile, File(...)],
) -> dict:
    return await service.speech_to_text(audio)


@router.post("/suggest-replies", response_model=SuggestedRepliesResponse)
async def suggest_replies(
    body: SuggestRepliesRequest, current_user: CurrentUser, service: Service
) -> SuggestedRepliesResponse:
    return SuggestedRepliesResponse(
        replies=await service.suggest_replies(body.messages, body.count, body.tone)
    )


@router.post("/rewrite", response_model=TextResult)
async def rewrite(body: RewriteRequest, current_user: CurrentUser, service: Service) -> TextResult:
    return TextResult(result=await service.rewrite(body.text, body.tone))


@router.post("/translate", response_model=TextResult)
async def translate(
    body: TranslateRequest, current_user: CurrentUser, service: Service
) -> TextResult:
    return TextResult(result=await service.translate(body.text, body.target_language))


@router.post("/summarize-chat", response_model=TextResult)
async def summarize(
    body: SummarizeRequest, current_user: CurrentUser, service: Service
) -> TextResult:
    return TextResult(result=await service.summarize(body.messages, body.max_words))


@router.post("/search", response_model=SemanticSearchResponse)
async def semantic_search(
    body: SemanticSearchRequest, current_user: CurrentUser, service: Service
) -> SemanticSearchResponse:
    return SemanticSearchResponse(
        matches=await service.semantic_search(body.query, body.texts, body.limit)
    )
