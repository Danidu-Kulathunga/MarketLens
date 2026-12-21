import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import PaginationMeta


class AIChatRequest(BaseModel):
    """User chat request payload (M4-01 & M4-05 contract)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    conversation_id: Optional[uuid.UUID] = None
    message: str = Field(
        min_length=1,
        max_length=1000,
        description="Analyst question mentioning a stock ticker symbol (1-1000 chars).",
    )


class AIInterpretationOut(BaseModel):
    message: str
    disclaimer: str


class ContextSourceOut(BaseModel):
    service: str
    type: str
    symbol: str
    retrieved_at: str


class AIChatResponseOut(BaseModel):
    """Chat turn response explicitly separating actual data, calculated values, and AI interpretation."""

    conversation_id: uuid.UUID
    message_id: uuid.UUID
    symbol: str
    actual_data: dict[str, Any]
    calculated_values: dict[str, Any]
    ai_interpretation: AIInterpretationOut
    context_sources: list[ContextSourceOut]


class AIMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    actual_data: Optional[dict[str, Any]] = None
    calculated_values: Optional[dict[str, Any]] = None
    ai_interpretation: Optional[dict[str, Any]] = None
    context_sources: Optional[list[dict[str, Any]]] = None
    created_at: datetime


class AIConversationSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AIConversationDetailOut(BaseModel):
    conversation: AIConversationSummaryOut
    messages: list[AIMessageOut]


class AIConversationListOut(BaseModel):
    items: list[AIConversationSummaryOut]
    pagination: PaginationMeta