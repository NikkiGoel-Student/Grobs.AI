"""
AI status contract (D-007, D-013). Every AI call returns a real model result or raises an AIError;
callers turn the error into an explicit response with `unavailable_payload()`.

The only file that imports the `anthropic` SDK is app/ai/client.py.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional

UNAVAILABLE_REASON = "AI features are not enabled yet. This feature needs an AI provider, which will be added in a later release."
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
    """True when the AI provider is configured with a key."""
    from app.core.config import settings
    return bool(settings.ANTHROPIC_API_KEY)


def require_available() -> None:
    if not available():
        raise AIUnavailableError()


def gateway():
    """
    The gateway module (`app.ai.client`), after checking that AI is configured. Importing the SDK takes
    seconds, so it is never imported when AI is off (Q7.2); when AI is on, the API imports it at startup.
    """
    require_available()
    from app.ai import client
    return client


def unavailable_payload(error: AIError, feature: str, **extra: Any) -> Dict[str, Any]:
    """Standard API body for an AI result that could not be produced."""
    return {"status": error.status.value, "reason": error.reason, "feature": feature, **extra}
