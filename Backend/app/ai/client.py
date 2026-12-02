"""
The AI gateway (AI.1): Anthropic only (D-002), async, structured or streamed, with a monthly budget
per user and token usage in the logs. No other file imports the SDK.

A refusal, a truncated answer or an answer that does not fit the schema is AIFailedError, never a
partial result. The server-side fallback beta lets the API re-run a policy-declined request on
another Claude model.
"""
from datetime import datetime
from functools import lru_cache
from typing import Any, AsyncIterator, Dict, List, Type, TypeVar

import anthropic
import redis.asyncio as aioredis
from pydantic import BaseModel, ValidationError

from app.ai import AIFailedError, AIUnavailableError, require_available
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)
# dollars per million tokens (input, output), for the budget and the cost log
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.1, 0.5)}
_FALLBACK: Dict[str, Any] = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


@lru_cache(maxsize=1)
def _client() -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=60.0, max_retries=2)


def _budget_key(user_id: int) -> str:
    return f"grobs:ai:cost:{user_id}:{datetime.utcnow():%Y-%m}"


async def _redis_call(fn):
    if not settings.REDIS_URL or settings.ENVIRONMENT.lower() == "testing":
        return None
    r = aioredis.Redis.from_url(settings.REDIS_URL)
    try:
        return await fn(r)
    finally:
        await r.aclose()


async def _check_budget(user_id: int) -> None:
    spent = await _redis_call(lambda r: r.get(_budget_key(user_id)))
    if spent and float(spent) >= settings.AI_MONTHLY_BUDGET_USD:
        raise AIUnavailableError("You have used this month's AI allowance. It resets on the first of next month.")


async def _record(user_id: int, feature: str, usage) -> None:
    pin, pout = PRICES.get(settings.AI_MODEL, PRICES["claude-opus-5-5"])
    cost = (usage.input_tokens * pin + (usage.cache_read_input_tokens or 0) * pin * 0.1 + (usage.cache_creation_input_tokens or 0) * pin * 1.25
            + usage.output_tokens * pout) / 1e6
    logger.info(f"ai feature={feature} user={user_id} model={settings.AI_MODEL} in={usage.input_tokens} out={usage.output_tokens} cost_usd={cost:.5f}")

    async def add(r):
        await r.incrbyfloat(_budget_key(user_id), cost)
        await r.expire(_budget_key(user_id), 40 * 86400)
    await _redis_call(add)


def _translate(exc: Exception, feature: str) -> Exception:
    logger.error(f"ai feature={feature} failed: {type(exc).__name__}")
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return AIUnavailableError("AI features are not available: the provider rejected our credentials.")
    if isinstance(exc, anthropic.RateLimitError):
        return AIFailedError("The AI service is busy. Please try again in a minute.")
    if isinstance(exc, anthropic.BadRequestError):
        return AIFailedError("The AI service could not process this text.")
    return AIFailedError()


def _system(text: str) -> List[Dict[str, Any]]:
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


async def structured(user_id: int, feature: str, system: str, content: str, schema: Type[T], max_tokens: int = 16000, effort: str = "low") -> T:
    """One call that returns a validated `schema` instance."""
    require_available()
    await _check_budget(user_id)
    try:
        resp = await _client().beta.messages.parse(model=settings.AI_MODEL, max_tokens=max_tokens, system=_system(system),
                                                   messages=[{"role": "user", "content": content}], output_format=schema,
                                                   output_config={"effort": effort}, **_FALLBACK)
    except (anthropic.APIError, ValidationError) as exc:
        raise _translate(exc, feature) from exc
    await _record(user_id, feature, resp.usage)
    if resp.stop_reason in ("refusal", "max_tokens") or resp.parsed_output is None:
        raise AIFailedError("The AI declined this request." if resp.stop_reason == "refusal" else None)
    return resp.parsed_output


async def stream(user_id: int, feature: str, system: str, messages: List[Dict[str, str]], max_tokens: int = 8000) -> AsyncIterator[str]:
    """Text chunks of a streamed reply."""
    require_available()
    await _check_budget(user_id)
    try:
        async with _client().beta.messages.stream(model=settings.AI_MODEL, max_tokens=max_tokens, system=_system(system), messages=messages,
                                                  output_config={"effort": "low"}, **_FALLBACK) as s:
            async for text in s.text_stream:
                yield text
            final = await s.get_final_message()
    except anthropic.APIError as exc:
        raise _translate(exc, feature) from exc
    await _record(user_id, feature, final.usage)
    if final.stop_reason == "refusal":
        raise AIFailedError("The AI declined this request.")
