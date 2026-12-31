import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.llm import DECISION_SUPPORT_DISCLAIMER, TrackedLlmService, build_financial_prompt
from app.repositories.ai_repository import AIRepository
from app.schemas.ai_chat import (
    AIChatRequest,
    AIChatResponseOut,
    AIConversationDetailOut,
    AIConversationListOut,
    AIConversationSummaryOut,
    AIInterpretationOut,
    AIMessageOut,
    ContextSourceOut,
)
from app.schemas.common import PaginationMeta
from app.services.market_context import MarketContextClient


MAX_CONVERSATION_TITLE_LENGTH: int = 80
DEFAULT_CONVERSATIONS_PAGE_LIMIT: int = 20


def _build_conversation_title(symbol: str, message: str) -> str:
    """Create a concise, bounded conversation title prefixed with the detected symbol."""
    prefix = f"{symbol}: "
    max_body = MAX_CONVERSATION_TITLE_LENGTH - len(prefix)
    snippet = message.strip()
    if len(snippet) > max_body:
        snippet = snippet[: max_body - 3].rstrip() + "..."
    return f"{prefix}{snippet}"


class AIChatService:
    """Orchestrates grounded AI chat turns and user-scoped conversation history."""

    def __init__(
        self,
        db: Session,
        *,
        llm_service: Optional[TrackedLlmService] = None,
        market_client: Optional[MarketContextClient] = None,
    ) -> None:
        self.db = db
        self.repo = AIRepository(db)
        self.llm_service = llm_service or TrackedLlmService(db)
        self.market_client = market_client or MarketContextClient()

    def _raise_missing_or_forbidden(self, conversation_id: uuid.UUID) -> None:
        if self.repo.conversation_exists(conversation_id):
            raise AppError(
                code="FORBIDDEN",
                message="You do not have access to this conversation.",
                status_code=403,
            )
        raise AppError(
            code="CONVERSATION_NOT_FOUND",
            message="Conversation not found.",
            status_code=404,
        )

    def chat(
        self,
        *,
        user_id: uuid.UUID,
        payload: AIChatRequest,
        authorization_header: Optional[str] = None,
    ) -> AIChatResponseOut:
        conversation = None
        if payload.conversation_id is not None:
            conversation = self.repo.get_conversation(payload.conversation_id, user_id)
            if conversation is None:
                self._raise_missing_or_forbidden(payload.conversation_id)

        context = self.market_client.retrieve_context(
            payload.message,
            authorization_header=authorization_header,
        )

        llm_request = build_financial_prompt(
            user_question=payload.message,
            actual_data=context.actual_data,
            calculated_values=context.calculated_values,
            context_sources=context.context_sources,
        )

        llm_response = self.llm_service.generate_for_user(
            user_id=user_id,
            conversation_id=conversation.id if conversation else None,
            request=llm_request,
        )

        if conversation is None:
            title = _build_conversation_title(context.symbol, payload.message)
            conversation = self.repo.create_conversation(user_id=user_id, title=title)

        self.repo.add_message(
            conversation_id=conversation.id,
            user_id=user_id,
            role="user",
            content=payload.message,
        )

        interpretation_payload = {
            "message": llm_response.content,
            "disclaimer": DECISION_SUPPORT_DISCLAIMER,
        }
        assistant_msg = self.repo.add_message(
            conversation_id=conversation.id,
            user_id=user_id,
            role="assistant",
            content=llm_response.content,
            actual_data=context.actual_data,
            calculated_values=context.calculated_values,
            ai_interpretation=interpretation_payload,
            context_sources=context.context_sources,
        )

        self.repo.create_analysis(
            user_id=user_id,
            symbol=context.symbol,
            message_id=assistant_msg.id,
            actual_data=context.actual_data,
            calculated_values=context.calculated_values,
            ai_interpretation=interpretation_payload,
            disclaimer=DECISION_SUPPORT_DISCLAIMER,
        )

        return AIChatResponseOut(
            conversation_id=conversation.id,
            message_id=assistant_msg.id,
            symbol=context.symbol,
            actual_data=context.actual_data,
            calculated_values=context.calculated_values,
            ai_interpretation=AIInterpretationOut(**interpretation_payload),
            context_sources=[ContextSourceOut(**src) for src in context.context_sources],
        )

    def list_conversations(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = DEFAULT_CONVERSATIONS_PAGE_LIMIT,
        offset: int = 0,
    ) -> AIConversationListOut:
        items = self.repo.list_conversations(user_id=user_id, limit=limit, offset=offset)
        total = self.repo.count_conversations(user_id=user_id)
        return AIConversationListOut(
            items=[AIConversationSummaryOut.model_validate(conv) for conv in items],
            pagination=PaginationMeta(
                limit=limit,
                offset=offset,
                total=total,
                has_more=(offset + len(items)) < total,
            ),
        )

    def get_conversation(
        self,
        *,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> AIConversationDetailOut:
        conversation = self.repo.get_conversation(conversation_id, user_id)
        if conversation is None:
            self._raise_missing_or_forbidden(conversation_id)
        messages = self.repo.list_messages(conversation_id, user_id)
        return AIConversationDetailOut(
            conversation=AIConversationSummaryOut.model_validate(conversation),
            messages=[AIMessageOut.model_validate(msg) for msg in messages],
        )

    def delete_conversation(
        self,
        *,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        deleted = self.repo.delete_conversation(conversation_id, user_id)
        if not deleted:
            self._raise_missing_or_forbidden(conversation_id)