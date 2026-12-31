import os
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Any, Callable, Optional, Sequence

import httpx
from sqlalchemy.orm import Session

from app.schemas.dashboard import DashboardOut, WidgetEnvelopeOut, WidgetErrorOut
from app.services.notification_service import NotificationService

DEFAULT_OVERVIEW_SYMBOLS: tuple[str, ...] = ("AAPL", "MSFT", "NVDA", "SPY")
DEFAULT_WIDGET_TIMEOUT_SECONDS: float = 3.0
DASHBOARD_RECENT_NOTIFICATIONS_LIMIT: int = 5


def _unwrap_data(payload: Any) -> Any:
    if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], (dict, list)):
        return payload["data"]
    return payload


def _unavailable_widget() -> WidgetEnvelopeOut:
    return WidgetEnvelopeOut(status="unavailable", data=None, error=None)


class DashboardService:
    """Aggregates per-user dashboard widgets with per-widget timeouts and fault isolation."""

    def __init__(
        self,
        db: Session,
        *,
        market_base_url: Optional[str] = None,
        widget_timeout_seconds: Optional[float] = None,
        market_transport: Optional[httpx.BaseTransport] = None,
        notification_service: Optional[NotificationService] = None,
    ) -> None:
        self._market_base_url = (
            market_base_url or os.getenv("MARKET_SERVICE_URL", "http://market-service:8001")
        ).rstrip("/")
        self._widget_timeout_seconds = (
            widget_timeout_seconds
            if widget_timeout_seconds is not None
            else float(os.getenv("DASHBOARD_WIDGET_TIMEOUT_SECONDS", str(DEFAULT_WIDGET_TIMEOUT_SECONDS)))
        )
        self._market_transport = market_transport
        self._notification_service = notification_service or NotificationService(db)

    def _run_widget_safely(
        self, widget_label: str, fn: Callable[[], dict[str, Any]]
    ) -> WidgetEnvelopeOut:
        """Run a single widget with a hard timeout; never let one widget fail the whole response."""
        executor = ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(fn)
            data = future.result(timeout=self._widget_timeout_seconds)
            return WidgetEnvelopeOut(status="success", data=data, error=None)
        except (FuturesTimeoutError, TimeoutError, httpx.TimeoutException):
            return WidgetEnvelopeOut(
                status="error",
                data=None,
                error=WidgetErrorOut(
                    code="SERVICE_TIMEOUT",
                    message=f"{widget_label} timed out.",
                ),
            )
        except Exception:
            return WidgetEnvelopeOut(
                status="error",
                data=None,
                error=WidgetErrorOut(
                    code="SERVICE_UNAVAILABLE",
                    message=f"{widget_label} is currently unavailable.",
                ),
            )
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    def _fetch_market_overview(
        self,
        symbols: Sequence[str],
        authorization_header: Optional[str],
    ) -> dict[str, Any]:
        headers: dict[str, str] = {}
        if authorization_header:
            headers["Authorization"] = authorization_header

        quotes: list[dict[str, Any]] = []
        with httpx.Client(
            timeout=self._widget_timeout_seconds,
            transport=self._market_transport,
        ) as client:
            for sym in symbols:
                response = client.get(
                    f"{self._market_base_url}/api/v1/market/quote/{sym.upper()}",
                    headers=headers,
                )
                if response.status_code != 200:
                    raise RuntimeError(f"Market service returned HTTP {response.status_code}")
                data = _unwrap_data(response.json())
                if isinstance(data, dict):
                    quotes.append(data)

        if not quotes:
            raise RuntimeError("Market overview returned no quotes.")
        return {"quotes": quotes, "count": len(quotes)}

    def _fetch_notifications_summary(self, user_id: uuid.UUID) -> dict[str, Any]:
        unread = self._notification_service.get_unread_count(user_id)
        recent = self._notification_service.list_notifications(
            user_id=user_id,
            limit=DASHBOARD_RECENT_NOTIFICATIONS_LIMIT,
            offset=0,
            include_archived=False,
        )
        return {
            "unread_count": unread.unread_count,
            "total": recent.pagination.total,
            "recent": [item.model_dump(mode="json") for item in recent.items],
        }

    def get_dashboard(
        self,
        *,
        user_id: uuid.UUID,
        authorization_header: Optional[str] = None,
        symbols: Sequence[str] = DEFAULT_OVERVIEW_SYMBOLS,
    ) -> DashboardOut:
        market_widget = self._run_widget_safely(
            "Market overview service",
            lambda: self._fetch_market_overview(symbols, authorization_header),
        )
        notifications_widget = self._run_widget_safely(
            "Notification service",
            lambda: self._fetch_notifications_summary(user_id),
        )
        return DashboardOut(
            market_overview=market_widget,
            notifications_summary=notifications_widget,
            portfolio_summary=_unavailable_widget(),
            watchlist_summary=_unavailable_widget(),
            news_sentiment=_unavailable_widget(),
            ai_insights=_unavailable_widget(),
        )