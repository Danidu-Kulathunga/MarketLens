class ProviderError(Exception):
    """Base exception for all external market-data provider failures."""

    code: str = "PROVIDER_ERROR"

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        retryable: bool = False,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.retryable = retryable
        self.status_code = status_code

    def __str__(self) -> str:
        status = f" (HTTP {self.status_code})" if self.status_code is not None else ""
        return f"[{self.provider}]{status} {self.message}"


class ProviderRateLimitError(ProviderError):
    """Raised when an upstream provider throttles requests (HTTP 429 or quota hit)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        retry_after: float | None = None,
        status_code: int | None = 429,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            retryable=True,
            status_code=status_code,
        )
        self.retry_after = retry_after


class ProviderSchemaError(ProviderError):
    """Raised when an upstream provider returns unexpected or malformed payloads."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(
            message,
            provider=provider,
            retryable=False,
            status_code=status_code,
        )


class ProviderUnconfiguredError(ProviderError):
    """Raised when a provider requires credentials (e.g. API key) that are not set."""

    def __init__(self, message: str, *, provider: str) -> None:
        super().__init__(
            message,
            provider=provider,
            retryable=False,
            status_code=None,
        )

class InvalidSymbolError(Exception):
    """Raised when a requested ticker symbol does not exist or has invalid format."""

    code: str = "INVALID_SYMBOL"

    def __init__(self, symbol: str, message: str | None = None) -> None:
        self.symbol = symbol
        self.message = message or f"The requested ticker symbol '{symbol}' was not found in market catalog."
        super().__init__(self.message)

class InvalidDateRangeError(Exception):
    """Raised when from/to date query parameters are invalid or exceed max range."""

    code: str = "VALIDATION_ERROR"

    def __init__(self, message: str, *, field: str = "from") -> None:
        self.message = message
        self.field = field
        super().__init__(message)