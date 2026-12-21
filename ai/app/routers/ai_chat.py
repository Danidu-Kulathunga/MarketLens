import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.auth import AuthUser, require_roles
from app.core.responses import success_response
from app.db.session import get_db
from app.llm import LlmClient, OpenAICompatibleLlmClient, TrackedLlmService
from app.schemas.ai_chat import (
    AIChatRequest,
    AIChatResponseOut,
    AIConversationDetailOut,
    AIConversationListOut,
)
from app.schemas.common import ErrorEnvelope, SuccessEnvelope
from app.services.ai_chat_service import AIChatService
from app.services.market_context import MarketContextClient

CHAT_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorEnvelope, "description": "Missing, invalid, or expired access token"},
    403: {"model": ErrorEnvelope, "description": "Forbidden (role not allowed or conversation owned by another user)"},
    404: {"model": ErrorEnvelope, "description": "Conversation not found"},
    422: {"model": ErrorEnvelope, "description": "Validation error or AI_MISSING_CONTEXT"},
    429: {"model": ErrorEnvelope, "description": "AI_RATE_LIMITED"},
    502: {"model": ErrorEnvelope, "description": "AI_PROVIDER_ERROR"},
    504: {"model": ErrorEnvelope, "description": "AI_TIMEOUT"},
}

router = APIRouter(prefix="/api/v1/ai", tags=["AI Chat"])


def get_llm_client() -> LlmClient:
    return OpenAICompatibleLlmClient()


def get_market_context_client() -> MarketContextClient:
    return MarketContextClient()


def get_ai_chat_service(
    db: Session = Depends(get_db),
    llm_client: LlmClient = Depends(get_llm_client),
    market_client: MarketContextClient = Depends(get_market_context_client),
) -> AIChatService:
    return AIChatService(
        db,
        llm_service=TrackedLlmService(db, client=llm_client),
        market_client=market_client,
    )


@router.post(
    "/chat",
    response_model=SuccessEnvelope[AIChatResponseOut],
    responses=CHAT_ERROR_RESPONSES,
    summary="Send a grounded financial question to the AI Financial Assistant",
)
def chat_with_ai(
    payload: AIChatRequest,
    user: AuthUser = Depends(require_roles("ROLE_ANALYST")),
    authorization: Optional[str] = Header(default=None),
    service: AIChatService = Depends(get_ai_chat_service),
) -> dict[str, Any]:
    result = service.chat(
        user_id=user.id,
        payload=payload,
        authorization_header=authorization,
    )
    return success_response(result)


@router.get(
    "/conversations",
    response_model=SuccessEnvelope[AIConversationListOut],
    responses={
        401: CHAT_ERROR_RESPONSES[401],
        403: CHAT_ERROR_RESPONSES[403],
        422: CHAT_ERROR_RESPONSES[422],
    },
    summary="List current analyst's AI conversation history (paginated)",
)
def list_conversations(
    limit: int = Query(default=20, ge=1, le=100, description="Max conversations to return (1-100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    user: AuthUser = Depends(require_roles("ROLE_ANALYST")),
    service: AIChatService = Depends(get_ai_chat_service),
) -> dict[str, Any]:
    result = service.list_conversations(user_id=user.id, limit=limit, offset=offset)
    return success_response(result)


@router.get(
    "/conversations/{conversation_id}",
    response_model=SuccessEnvelope[AIConversationDetailOut],
    responses={
        401: CHAT_ERROR_RESPONSES[401],
        403: CHAT_ERROR_RESPONSES[403],
        404: CHAT_ERROR_RESPONSES[404],
    },
    summary="Get a conversation and all its messages (owned by current analyst)",
)
def get_conversation(
    conversation_id: uuid.UUID,
    user: AuthUser = Depends(require_roles("ROLE_ANALYST")),
    service: AIChatService = Depends(get_ai_chat_service),
) -> dict[str, Any]:
    result = service.get_conversation(conversation_id=conversation_id, user_id=user.id)
    return success_response(result)


@router.delete(
    "/conversations/{conversation_id}",
    response_model=SuccessEnvelope[dict[str, Any]],
    responses={
        401: CHAT_ERROR_RESPONSES[401],
        403: CHAT_ERROR_RESPONSES[403],
        404: CHAT_ERROR_RESPONSES[404],
    },
    summary="Delete a conversation and its messages (owned by current analyst)",
)
def delete_conversation(
    conversation_id: uuid.UUID,
    user: AuthUser = Depends(require_roles("ROLE_ANALYST")),
    service: AIChatService = Depends(get_ai_chat_service),
) -> dict[str, Any]:
    service.delete_conversation(conversation_id=conversation_id, user_id=user.id)
    return success_response({"deleted": True, "id": str(conversation_id)})