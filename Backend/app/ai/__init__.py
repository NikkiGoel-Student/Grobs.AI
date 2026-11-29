"""
AI status contract (ROADMAP F0.4; decisions D-007, D-013).

Every AI call either returns a real model result or raises an AIError. There are no placeholder
replies and no rule-based results disguised as AI output. Callers turn an AIError into an explicit
response with `unavailable_payload()` so the UI can tell the user what happened.

- AIUnavailableError: no AI provider is configured (the normal state until Phase AI).
- AIFailedError: a provider is configured but every attempt failed (timeout, quota, bad output).

The Anthropic client itself arrives in Phase AI (AI.1) behind this same contract.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional

UNAVAILABLE_REASON = (
    "AI features are not enabled yet. This feature needs an AI provider, "
    "which will be added in a later release."
)
FAILED_REASON = "The AI service could not complete this request. Please try again in a moment."


class AIStatus(str, Enum):
    OK = "ok"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class AIError(Exception):
    """Base class: an AI call produced no real result."""

    status: AIStatus = AIStatus.FAILED
    default_reason: str = FAILED_REASON

    def __init__(self, reason: Optional[str] = None):
        self.reason = reason or self.default_reason
        super().__init__(self.reason)


class AIUnavailableError(AIError):
    status = AIStatus.UNAVAILABLE
    default_reason = UNAVAILABLE_REASON


class AIFailedError(AIError):
    status = AIStatus.FAILED
    default_reason = FAILED_REASON


def available() -> bool:
    """True when at least one AI provider is configured with a key."""
    from app.services.llm_service import llm_service
    return llm_service.has_provider()


def require_available() -> None:
    """Raise AIUnavailableError when no provider is configured."""
    if not available():
        raise AIUnavailableError()


def unavailable_payload(error: AIError, feature: str, **extra: Any) -> Dict[str, Any]:
    """Standard API body for an AI result that could not be produced."""
    return {"status": error.status.value, "reason": error.reason, "feature": feature, **extra}
