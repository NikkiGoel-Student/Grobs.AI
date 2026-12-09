import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.database.session import get_db
from app.models import SubscriptionPlan, User
from app.modules.billing import service
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/api/subscriptions", tags=["Billing"])
logger = get_logger(__name__)


class CheckoutBody(BaseModel):
    plan: str


@router.get("/plans")
def plans(db: Session = Depends(get_db)):
    service.ensure_plans(db)
    rows = db.query(SubscriptionPlan).filter(SubscriptionPlan.is_active.is_(True), SubscriptionPlan.code.isnot(None)).order_by(SubscriptionPlan.price).all()
    return {"plans": [service.plan_dict(p) for p in rows], "payments_available": bool(settings.STRIPE_SECRET_KEY),
            "test_mode": (settings.STRIPE_SECRET_KEY or "").startswith("sk_test_")}


@router.get("/my")
def mine(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sub, plan = service.current(db, user)
    return {"plan": service.plan_dict(plan), "usage": service.usage(db, user), "can_manage": bool(user.stripe_customer_id and settings.STRIPE_SECRET_KEY),
            "subscription": sub and {"status": sub.status, "renews_or_ends": sub.end_date and sub.end_date.isoformat() + "Z",
                                     "cancel_at_period_end": sub.cancel_at_period_end}}


@router.post("/checkout")
def checkout(body: CheckoutBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"url": service.checkout(db, user, body.plan)}


@router.post("/portal")
def portal(user: User = Depends(get_current_user)):
    return {"url": service.portal(user)}


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request, db: Session = Depends(get_db)):
    if not settings.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(503, "Webhook not configured")
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""), settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.error.SignatureVerificationError):
        logger.warning("Rejected Stripe webhook with invalid payload or signature")
        raise HTTPException(400, "Invalid webhook")
    from starlette.concurrency import run_in_threadpool
    return {"received": True, "applied": await run_in_threadpool(service.apply_event, db, event)}
