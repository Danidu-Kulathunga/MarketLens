import os
import time
from typing import Any, Callable, Optional

import httpx

from app.core.errors import AppError
from app.llm.interface import LlmClient, LlmRequest, LlmResponse

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class OpenAICompatibleLlmClient(LlmClient):
    """HTTP LLM client compatible with Groq, Gemini OpenAI endpoint, OpenAI, OpenRouter, and Ollama."""

    def __init__(
        self,
        *,
        provider: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        backoff_base_seconds: float = 0.5,
        transport: Optional[httpx.BaseTransport] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._provider = provider or os.getenv("LLM_PROVIDER", "openai-compatible")
        self._base_url = (base_url or os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")).rstrip("/")
        self._model = model or os.getenv("LLM_MODEL", "llama-3.1-8b-instant")
        self._timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else float(os.getenv("LLM_TIMEOUT_SECONDS", "15"))
        )
        self._max_retries = (
            max_retries if max_retries is not None else int(os.getenv("LLM_MAX_RETRIES", "2"))
        )
        self._backoff_base_seconds = backoff_base_seconds
        self._transport = transport
        self._sleep_fn = sleep_fn

    @property
    def provider_name(self) -> str:
        return self._provider

    @property
    def model_name(self) -> str:
        return self._model

    def _get_api_key(self) -> str:
        """Read API key strictly from environment variables (never hardcoded)."""
        api_key = os.getenv("LLM_API_KEY", "").strip()
        if not api_key or api_key == "your_llm_api_key_here":
            raise AppError(
                code="AI_PROVIDER_ERROR",
                message="AI provider API key is not configured.",
                status_code=502,
            )
        return api_key

    def _build_payload(self, request: LlmRequest) -> dict[str, Any]:
        return {
            "model": self._model,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        }

    def _parse_response(self, response: httpx.Response, latency_ms: int) -> LlmResponse:
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AppError(
                code="AI_PROVIDER_ERROR",
                message="AI provider returned an unexpected response format.",
                status_code=502,
            ) from exc

        if not isinstance(content, str) or not content.strip():
            raise AppError(
                code="AI_PROVIDER_ERROR",
                message="AI provider returned an empty response.",
                status_code=502,
            )

        usage = body.get("usage") or {}
        return LlmResponse(
            content=content.strip(),
            provider=self._provider,
            model=str(body.get("model") or self._model),
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    def _map_http_status_error(self, status_code: int) -> AppError:
        if status_code == 429:
            return AppError(
                code="AI_RATE_LIMITED",
                message="AI provider rate limit exceeded. Please try again shortly.",
                status_code=429,
            )
        return AppError(
            code="AI_PROVIDER_ERROR",
            message="External AI provider failed to complete the request.",
            status_code=502,
        )

    def _send_once(self, client: httpx.Client, api_key: str, request: LlmRequest) -> tuple[Optional[LlmResponse], Optional[AppError], bool]:
        started = time.perf_counter()
        try:
            response = client.post(
                f"{self._base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=self._build_payload(request),
            )
        except httpx.TimeoutException:
            return None, AppError("AI_TIMEOUT", "The AI provider did not respond in time.", status_code=504), True
        except httpx.HTTPError:
            return None, AppError("AI_PROVIDER_ERROR", "Failed to reach external AI provider.", status_code=502), True

        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        if response.status_code == 200:
            return self._parse_response(response, latency_ms), None, False

        mapped_error = self._map_http_status_error(response.status_code)
        should_retry = response.status_code in RETRYABLE_STATUS_CODES
        return None, mapped_error, should_retry

    def generate(self, request: LlmRequest) -> LlmResponse:
        api_key = self._get_api_key()
        last_error: Optional[AppError] = None
        total_attempts = max(1, self._max_retries + 1)

        with httpx.Client(timeout=self._timeout_seconds, transport=self._transport) as client:
            for attempt in range(total_attempts):
                result, error, should_retry = self._send_once(client, api_key, request)
                if result is not None:
                    return result
                last_error = error
                if not should_retry or attempt >= total_attempts - 1:
                    break
                delay = self._backoff_base_seconds * (2 ** attempt)
                self._sleep_fn(delay)

        raise last_error or AppError("AI_PROVIDER_ERROR", "AI request failed.", status_code=502)