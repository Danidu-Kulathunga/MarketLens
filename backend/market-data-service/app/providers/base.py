from abc import ABC, abstractmethod
from datetime import date
import time
from typing import Callable, Literal

import httpx

from app.exceptions import ProviderError, ProviderRateLimitError
from app.schemas.canonical import (
    CanonicalInstrument,
    CanonicalPriceBar,
    CanonicalQuote,
    ProviderHealthSnapshot,
)


class MarketDataProvider(ABC):
    """Provider-agnostic contract implemented by every external market-data adapter."""

    code: str
    role: Literal["Universal", "Silent Primary", "Backup"]

    @abstractmethod
    def get_quote(self, symbol: str) -> CanonicalQuote:
        """Fetch the latest quote for a single normalized symbol."""

    @abstractmethod
    def get_batch_quotes(self, symbols: list[str] | None = None) -> list[CanonicalQuote]:
        """Fetch latest quotes for multiple symbols (or full market snapshot if None)."""

    @abstractmethod
    def get_historical_bars(
        self,
        symbol: str,
        *,
        start: date | None = None,
        end: date | None = None,
        interval: str = "1d",
    ) -> list[CanonicalPriceBar]:
        """Fetch historical OHLCV candles for a symbol."""

    @abstractmethod
    def search_symbols(self, query: str) -> list[CanonicalInstrument]:
        """Search instruments by ticker or company name."""

    @abstractmethod
    def health_check(self) -> ProviderHealthSnapshot:
        """Probe upstream connectivity and return live health + latency telemetry."""


def request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    provider: str,
    max_retries: int = 3,
    backoff_base: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    **kwargs,
) -> httpx.Response:
    """
    Execute an HTTP request with timeout, exponential backoff, and 429 rate-limit handling.
    All network/HTTP failures are translated into ProviderError subclasses.
    """
    last_error: ProviderError | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            last_error = ProviderError(
                f"Request timed out: {exc}",
                provider=provider,
                retryable=True,
            )
        except httpx.HTTPError as exc:
            last_error = ProviderError(
                f"Network error: {exc}",
                provider=provider,
                retryable=True,
            )
        else:
            if response.status_code == 429:
                retry_after_raw = response.headers.get("Retry-After")
                retry_after = float(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else None
                last_error = ProviderRateLimitError(
                    "Rate limit exceeded by upstream provider",
                    provider=provider,
                    retry_after=retry_after,
                )
            elif response.status_code >= 500:
                last_error = ProviderError(
                    f"Upstream server error: HTTP {response.status_code}",
                    provider=provider,
                    retryable=True,
                    status_code=response.status_code,
                )
            elif response.status_code >= 400:
                # 4xx (other than 429) is a client/auth/symbol error — do NOT retry
                raise ProviderError(
                    f"Upstream client error: HTTP {response.status_code}",
                    provider=provider,
                    retryable=False,
                    status_code=response.status_code,
                )
            else:
                return response

        # Retry with exponential backoff if attempts remain
        if attempt < max_retries and last_error.retryable:
            delay = (
                last_error.retry_after
                if isinstance(last_error, ProviderRateLimitError) and last_error.retry_after is not None
                else backoff_base * (2**attempt)
            )
            sleep_fn(delay)
        else:
            break

    assert last_error is not None
    raise last_error