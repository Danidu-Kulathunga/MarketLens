import time
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.llm.client import OpenAICompatibleLlmClient
from app.llm.interface import LlmClient, LlmRequest, LlmResponse
from app.repositories.ai_repository import AIRepository

ERROR_CODE_TO_STATUS = {
    "AI_TIMEOUT": "timeout",
    "AI_RATE_LIMITED": "rate_limited",
}


class TrackedLlmService:
    """Executes LlmClient calls and records privacy-safe telemetry in ai_request_history."""

    def __init__(
        self,
        db: Session,
        client: Optional[LlmClient] = None,
    ) -> None:
        self.repo = AIRepository(db)
        self.client: LlmClient = client or OpenAICompatibleLlmClient()

    def generate_for_user(
        self,
        *,
        user_id: uuid.UUID,
        request: LlmRequest,
        conversation_id: Optional[uuid.UUID] = None,
    ) -> LlmResponse:
        """Invoke the configured LlmClient and log only non-sensitive metadata (no secrets/PII)."""
        started = time.perf_counter()
        try:
            response = self.client.generate(request)
        except AppError as exc:
            elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
            status = ERROR_CODE_TO_STATUS.get(exc.code, "error")
            self.repo.log_request_history(
                user_id=user_id,
                conversation_id=conversation_id,
                provider=self.client.provider_name,
                model=self.client.model_name,
                status=status,
                error_code=exc.code,
                latency_ms=elapsed_ms,
            )
            raise
        except Exception as exc:
            elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
            self.repo.log_request_history(
                user_id=user_id,
                conversation_id=conversation_id,
                provider=self.client.provider_name,
                model=self.client.model_name,
                status="error",
                error_code="AI_PROVIDER_ERROR",
                latency_ms=elapsed_ms,
            )
            raise AppError(
                code="AI_PROVIDER_ERROR",
                message="External AI provider failed to complete the request.",
                status_code=502,
            ) from exc

        self.repo.log_request_history(
            user_id=user_id,
            conversation_id=conversation_id,
            provider=response.provider,
            model=response.model,
            status="success",
            error_code=None,
            latency_ms=response.latency_ms,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
        )
        return response