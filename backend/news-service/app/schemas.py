"""
MarketLens - News & Intelligence Service API Schemas (v1)
Owner: Member 3 (Financial News & Market Intelligence)
Contract: docs/api/NEWS_API_CONTRACT_V1.md
"""
from datetime import datetime, timezone
from typing import Generic, Literal, Optional, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer

T = TypeVar("T")


def _serialize_utc_datetime(value: datetime) -> str:
    """Serialize a timestamp as a UTC ISO 8601 string ending in 'Z'."""
    if value.tzinfo is None:
        utc_value = value.replace(tzinfo=timezone.utc)
    else:
        utc_value = value.astimezone(timezone.utc)
    return utc_value.isoformat().replace("+00:00", "Z")


class Article(BaseModel):
    """Canonical news article representation for API v1."""

    model_config = ConfigDict(populate_by_name=True)

    id: UUID
    title: str
    source: str
    published_at: datetime = Field(alias="publishedAt")
    url: str
    summary: Optional[str] = None
    company_symbols: list[str] = Field(default_factory=list, alias="companySymbols")
    category: Optional[str] = None

    @field_serializer("published_at")
    def serialize_published_at(self, value: datetime) -> str:
        """Serialize publication timestamp as a UTC ISO 8601 string ending in 'Z'."""
        return _serialize_utc_datetime(value)


class CompanyContextProfile(BaseModel):
    """Canonical CSE company profile metadata attached to a 4-tier news context response."""

    model_config = ConfigDict(populate_by_name=True)

    symbol: str
    name: str
    base_symbol: str = Field(alias="baseSymbol")
    gics_sector_code: Optional[str] = Field(default=None, alias="gicsSectorCode")
    gics_sector_name: Optional[str] = Field(default=None, alias="gicsSectorName")
    secondary_sectors: list[str] = Field(default_factory=list, alias="secondarySectors")
    operating_segments: list[str] = Field(default_factory=list, alias="operatingSegments")
    macro_sensitivities: list[str] = Field(default_factory=list, alias="macroSensitivities")


class NewsContextItem(BaseModel):
    """Single ranked article selected for a company's 4-tier news intelligence context."""

    model_config = ConfigDict(populate_by_name=True)

    ref_id: int = Field(ge=1, alias="refId")
    tier: Literal["stock", "sector", "sri_lanka", "global"]
    article_id: UUID = Field(alias="articleId")
    source: str
    published_at: datetime = Field(alias="publishedAt")
    title: str
    summary: Optional[str] = None
    url: str
    sector_codes: list[str] = Field(default_factory=list, alias="sectorCodes")
    event_types: list[str] = Field(default_factory=list, alias="eventTypes")
    polarity_score: Optional[float] = Field(default=None, alias="polarityScore")
    uncertainty_risk_score: Optional[float] = Field(default=None, alias="uncertaintyRiskScore")
    relevance_score: float = Field(alias="relevanceScore")
    selection_reason: str = Field(alias="selectionReason")

    @field_serializer("published_at")
    def serialize_published_at(self, value: datetime) -> str:
        """Serialize publication timestamp as a UTC ISO 8601 string ending in 'Z'."""
        return _serialize_utc_datetime(value)


class StockNewsContext(BaseModel):
    """Deterministic 4-tier news intelligence context bundle for a CSE company."""

    model_config = ConfigDict(populate_by_name=True)

    company_profile: CompanyContextProfile = Field(alias="companyProfile")
    window_days: int = Field(ge=1, le=30, alias="windowDays")
    generated_at: datetime = Field(alias="generatedAt")
    tier_counts: dict[str, int] = Field(alias="tierCounts")
    dropped_noise_counts: dict[str, int] = Field(alias="droppedNoiseCounts")
    deduped_story_count: int = Field(ge=0, alias="dedupedStoryCount")
    context_hash_sha256: str = Field(alias="contextHashSha256")
    items: list[NewsContextItem] = Field(default_factory=list)

    @field_serializer("generated_at")
    def serialize_generated_at(self, value: datetime) -> str:
        """Serialize generation timestamp as a UTC ISO 8601 string ending in 'Z'."""
        return _serialize_utc_datetime(value)


class Pagination(BaseModel):
    """Pagination metadata for list endpoints."""

    model_config = ConfigDict(populate_by_name=True)

    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100, alias="pageSize")
    total_items: int = Field(ge=0, alias="totalItems")
    total_pages: int = Field(ge=0, alias="totalPages")


class PaginatedArticles(BaseModel):
    """Paginated collection of canonical news articles."""

    items: list[Article]
    pagination: Pagination


class ErrorDetail(BaseModel):
    """Standardized error payload."""

    code: str
    message: str


class ApiResponse(BaseModel, Generic[T]):
    """Standard API response envelope."""

    success: bool
    data: Optional[T] = None
    error: Optional[ErrorDetail] = None
