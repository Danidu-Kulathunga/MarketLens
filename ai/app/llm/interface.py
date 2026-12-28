from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class LlmRequest:
    """Provider-agnostic input sent to any LlmClient implementation."""

    system_prompt: str
    user_prompt: str
    temperature: float = 0.2
    max_tokens: int = 500


@dataclass(frozen=True)
class LlmResponse:
    """Provider-agnostic output plus operational telemetry returned by an LlmClient."""

    content: str
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None


class LlmClient(ABC):
    """Abstract interface decoupling MarketLens from any specific LLM vendor."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the configured LLM provider (e.g. 'openai-compatible')."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the configured model (e.g. 'llama-3.1-8b-instant')."""

    @abstractmethod
    def generate(self, request: LlmRequest) -> LlmResponse:
        """Send a structured prompt to the LLM provider and return its response."""