"""Career chat over SSE (AI.5). Without a provider it answers 503 "unavailable"; nothing is canned."""
import json
from typing import List, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import AIError, require_available, unavailable_payload
from app.database.session import get_db
from app.models import Resume, User
from app.modules.interview import ai
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/ai", tags=["AI"])


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatBody(BaseModel):
    messages: List[Message] = Field(min_length=1, max_length=40)


def _context(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id, Resume.document.isnot(None)).order_by(Resume.updated_at.desc()).first()
    return user.id, resume.get_document().text() if resume else ""


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    try:
        require_available()
        return {"status": "ok"}
    except AIError as exc:
        return unavailable_payload(exc, "ai")


@router.post("/chat")
async def chat(body: ChatBody, context=Depends(_context)):
    if body.messages[0].role != "user" or body.messages[-1].role != "user":
        return JSONResponse(status_code=422, content={"detail": "The conversation must start and end with your message."})
    user_id, text = context
    try:
        chunks = ai.chat(user_id, text, [m.model_dump() for m in body.messages])
        first = await anext(chunks)            # errors before any text become a proper status code
    except StopAsyncIteration:
        first = ""
    except AIError as exc:
        return JSONResponse(status_code=503, content=unavailable_payload(exc, "career_chat", reply=None))

    async def events():
        yield f"data: {json.dumps({'text': first})}\n\n"
        try:
            async for chunk in chunks:
                yield f"data: {json.dumps({'text': chunk})}\n\n"
            yield "event: done\ndata: {}\n\n"
        except AIError as exc:
            yield f"event: failed\ndata: {json.dumps(unavailable_payload(exc, 'career_chat'))}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
