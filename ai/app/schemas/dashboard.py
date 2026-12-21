from typing import Any, Literal, Optional

from pydantic import BaseModel

WidgetStatus = Literal["success", "error", "unavailable"]


class WidgetErrorOut(BaseModel):
    code: str
    message: str


class WidgetEnvelopeOut(BaseModel):
    """Per-widget wrapper allowing partial failures without failing the whole dashboard."""

    status: WidgetStatus
    data: Optional[Any] = None
    error: Optional[WidgetErrorOut] = None


class DashboardOut(BaseModel):
    market_overview: WidgetEnvelopeOut
    notifications_summary: WidgetEnvelopeOut
    portfolio_summary: WidgetEnvelopeOut
    watchlist_summary: WidgetEnvelopeOut
    news_sentiment: WidgetEnvelopeOut
    ai_insights: WidgetEnvelopeOut