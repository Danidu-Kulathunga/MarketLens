import json
from typing import Any, Optional

from app.llm.interface import LlmRequest

DECISION_SUPPORT_DISCLAIMER = (
    "This analysis is provided for decision-support purposes only and does not "
    "constitute financial advice or a guarantee of future performance."
)

DECISION_SUPPORT_SYSTEM_PROMPT = (
    "You are the MarketLens AI Financial Research Assistant. "
    "Your role is strictly decision-support interpretation based on the verified data provided.\n"
    "Mandatory rules:\n"
    "1. Use cautious, decision-support wording only. Never promise guaranteed outcomes, "
    "certain returns, or definitive buy/sell directives.\n"
    "2. Base every factual statement exclusively on the [ACTUAL MARKETLENS DATA] and "
    "[CALCULATED VALUES] sections. Never invent, estimate, or cite unsupported metrics, "
    "indicators, or prices that were not provided.\n"
    "3. Clearly distinguish observed facts from interpretation and briefly note key "
    "limitations or missing context when relevant.\n"
    "4. Keep your response concise, objective, and easy for an analyst to scan."
)


def _format_json_section(payload: Optional[Any]) -> str:
    if not payload:
        return "None provided."
    return json.dumps(payload, indent=2, sort_keys=True, default=str)


def build_financial_prompt(
    user_question: str,
    actual_data: dict[str, Any],
    calculated_values: Optional[dict[str, Any]] = None,
    context_sources: Optional[list[dict[str, Any]]] = None,
    *,
    temperature: float = 0.2,
    max_tokens: int = 500,
) -> LlmRequest:
    """Build a clearly sectioned LlmRequest separating actual data, calculated values, and instructions."""
    cleaned_question = user_question.strip()
    if not cleaned_question:
        raise ValueError("user_question must not be empty.")

    sections = [
        "=== ACTUAL MARKETLENS DATA ===",
        _format_json_section(actual_data),
        "",
        "=== CALCULATED VALUES ===",
        _format_json_section(calculated_values),
    ]

    if context_sources:
        sections.extend([
            "",
            "=== CONTEXT SOURCES ===",
            _format_json_section(context_sources),
        ])

    sections.extend([
        "",
        "=== USER QUESTION ===",
        cleaned_question,
        "",
        "=== INTERPRETATION INSTRUCTION ===",
        (
            "Provide a concise decision-support interpretation answering the user question "
            "using ONLY the ACTUAL MARKETLENS DATA and CALCULATED VALUES above. "
            "Do not fabricate unsupported metrics and do not present any outcome as guaranteed."
        ),
    ])

    return LlmRequest(
        system_prompt=DECISION_SUPPORT_SYSTEM_PROMPT,
        user_prompt="\n".join(sections),
        temperature=temperature,
        max_tokens=max_tokens,
    )