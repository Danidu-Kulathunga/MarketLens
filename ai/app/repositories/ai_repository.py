import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.ai_models import AIAnalysis, AIConversation, AIMessage, AIRequestHistory


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AIRepository:
    """Data-access layer for AI conversations, messages, analyses, and request history."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_conversation(
        self, user_id: uuid.UUID, title: Optional[str] = None
    ) -> AIConversation:
        conversation = AIConversation(user_id=user_id, title=title)
        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)
        return conversation

    def list_conversations(
        self, user_id: uuid.UUID, limit: int = 20, offset: int = 0
    ) -> list[AIConversation]:
        stmt = (
            select(AIConversation)
            .where(AIConversation.user_id == user_id)
            .order_by(desc(AIConversation.updated_at))
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(stmt).all())

    def get_conversation(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[AIConversation]:
        stmt = select(AIConversation).where(
            AIConversation.id == conversation_id,
            AIConversation.user_id == user_id,
        )
        return self.db.scalars(stmt).first()

    def count_conversations(self, user_id: uuid.UUID) -> int:
        stmt = select(func.count(AIConversation.id)).where(
            AIConversation.user_id == user_id
        )
        return int(self.db.scalar(stmt) or 0)

    def conversation_exists(self, conversation_id: uuid.UUID) -> bool:
        stmt = select(AIConversation.id).where(AIConversation.id == conversation_id)
        return self.db.scalar(stmt) is not None
    
    def delete_conversation(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            return False
        self.db.delete(conversation)
        self.db.commit()
        return True

    def add_message(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
        content: str,
        actual_data: Optional[dict[str, Any]] = None,
        calculated_values: Optional[dict[str, Any]] = None,
        ai_interpretation: Optional[dict[str, Any]] = None,
        context_sources: Optional[list[dict[str, Any]]] = None,
    ) -> AIMessage:
        conversation = self.get_conversation(conversation_id, user_id)
        if conversation is None:
            raise PermissionError("Conversation not found or not owned by user.")

        message = AIMessage(
            conversation_id=conversation_id,
            user_id=user_id,
            role=role,
            content=content,
            actual_data=actual_data,
            calculated_values=calculated_values,
            ai_interpretation=ai_interpretation,
            context_sources=context_sources,
        )
        conversation.updated_at = utcnow()
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        return message

    def list_messages(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[AIMessage]:
        stmt = (
            select(AIMessage)
            .where(
                AIMessage.conversation_id == conversation_id,
                AIMessage.user_id == user_id,
            )
            .order_by(AIMessage.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def create_analysis(
        self,
        user_id: uuid.UUID,
        symbol: str,
        disclaimer: str,
        message_id: Optional[uuid.UUID] = None,
        actual_data: Optional[dict[str, Any]] = None,
        calculated_values: Optional[dict[str, Any]] = None,
        ai_interpretation: Optional[dict[str, Any]] = None,
    ) -> AIAnalysis:
        analysis = AIAnalysis(
            user_id=user_id,
            message_id=message_id,
            symbol=symbol.upper(),
            actual_data=actual_data,
            calculated_values=calculated_values,
            ai_interpretation=ai_interpretation,
            disclaimer=disclaimer,
        )
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def list_analyses(
        self, user_id: uuid.UUID, symbol: Optional[str] = None, limit: int = 20
    ) -> list[AIAnalysis]:
        stmt = select(AIAnalysis).where(AIAnalysis.user_id == user_id)
        if symbol:
            stmt = stmt.where(AIAnalysis.symbol == symbol.upper())
        stmt = stmt.order_by(desc(AIAnalysis.created_at)).limit(limit)
        return list(self.db.scalars(stmt).all())

    def log_request_history(
        self,
        user_id: uuid.UUID,
        provider: str,
        model: str,
        status: str,
        conversation_id: Optional[uuid.UUID] = None,
        error_code: Optional[str] = None,
        latency_ms: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
    ) -> AIRequestHistory:
        record = AIRequestHistory(
            user_id=user_id,
            conversation_id=conversation_id,
            provider=provider,
            model=model,
            status=status,
            error_code=error_code,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def list_request_history(
        self, user_id: uuid.UUID, limit: int = 20
    ) -> list[AIRequestHistory]:
        stmt = (
            select(AIRequestHistory)
            .where(AIRequestHistory.user_id == user_id)
            .order_by(desc(AIRequestHistory.created_at))
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())
