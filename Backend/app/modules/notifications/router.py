"""Notifications and the server-sent event stream."""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token
from app.database.session import SessionLocal, get_db
from app.models import Notification, User
from app.modules.notifications.service import channel
from app.utils.dependencies import get_current_user, oauth2_scheme, resolve_user

router = APIRouter(prefix="/api", tags=["Notifications"])
HEARTBEAT = 15
MAX_SECONDS = 15 * 60       # the browser reconnects with a fresh token


def _row(n: Notification) -> dict:
    return {"id": n.id, "title": n.title, "message": n.message, "type": n.type, "is_read": bool(n.is_read), "action_url": n.action_url,
            "created_at": n.created_at}


def _own(db: Session, user: User, notification_id: int) -> Notification:
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == user.id).first()
    if n is None:
        raise HTTPException(404, "Notification not found")
    return n


@router.get("/notifications")
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Notification).filter(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(50).all()
    return [_row(n) for n in rows]


@router.get("/notifications/unread-count")
def unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"count": db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).count()}


@router.put("/notifications/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read"}


@router.put("/notifications/{notification_id}/read")
def read_one(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _own(db, user, notification_id).is_read = True
    db.commit()
    return {"message": "Marked as read"}


@router.delete("/notifications/{notification_id}")
def delete(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, notification_id))
    db.commit()
    return {"message": "Notification deleted"}


def _user_id(token: str) -> int:
    # a short-lived session: the stream itself must not hold a database connection
    with SessionLocal() as db:
        user = resolve_user(db, decode_access_token(token))
        if user is None:
            raise HTTPException(401, "Could not validate credentials")
        return user.id


@router.get("/events")
async def events(request: Request, token: str = Depends(oauth2_scheme)):
    from starlette.concurrency import run_in_threadpool
    user_id = await run_in_threadpool(_user_id, token)
    if not settings.REDIS_URL:
        raise HTTPException(503, "Live updates are not available")
    import redis.asyncio as aioredis

    async def stream():
        client = aioredis.Redis.from_url(settings.REDIS_URL)
        pubsub = client.pubsub()
        await pubsub.subscribe(channel(user_id))
        loop = asyncio.get_running_loop()
        end, beat = loop.time() + MAX_SECONDS, loop.time()
        try:
            yield "event: ready\ndata: {}\n\n"
            while loop.time() < end and not await request.is_disconnected():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg:
                    body = json.loads(msg["data"])
                    yield f"event: {body['event']}\ndata: {json.dumps(body['data'])}\n\n"
                elif loop.time() - beat > HEARTBEAT:
                    beat = loop.time()
                    yield ": ping\n\n"
        finally:
            await pubsub.aclose()
            await client.aclose()

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
