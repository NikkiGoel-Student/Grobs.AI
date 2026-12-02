"""Create notifications and push live events to the browser (D-010)."""
import json
from functools import lru_cache
from typing import Any, Dict, Optional

import redis

from app.core.config import settings
from app.core.logging import get_logger
from app.models import Notification

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def _redis():
    return redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2)


def channel(user_id: int) -> str:
    return f"grobs:events:{user_id}"


def publish(user_id: int, event: str, data: Dict[str, Any]) -> None:
    """Best effort: the database stays the source of truth, a missed push only delays the UI."""
    if settings.ENVIRONMENT.lower() == "testing" or not settings.REDIS_URL:
        return
    try:
        _redis().publish(channel(user_id), json.dumps({"event": event, "data": data}))
    except redis.RedisError as exc:
        logger.warning(f"Live event not delivered: {type(exc).__name__}")


def notify(db, user_id: int, title: str, message: str, kind: str = "info", url: Optional[str] = None) -> Notification:
    row = Notification(user_id=user_id, title=title, message=message, type=kind, action_url=url)
    db.add(row)
    db.commit()
    publish(user_id, "notification", {"id": row.id, "title": title, "message": message, "type": kind, "action_url": url, "is_read": False,
                                      "created_at": row.created_at})
    return row
