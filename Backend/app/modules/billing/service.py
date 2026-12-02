"""
Plans, quotas and Stripe (P5.4).

Stripe Checkout takes the card, the Customer Portal handles changes and cancellation, webhooks are
the only thing that activates a paid plan. Without STRIPE_SECRET_KEY every billing call answers 503:
a payment is never simulated.
"""
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import stripe
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models import Resume, StripeEvent, SubscriptionPlan, UsageEvent, User, UserSubscription
from app.modules.notifications.service import notify

logger = get_logger(__name__)

# The plan catalogue. Prices are shown from Stripe's price id at checkout; amounts here are display values.
DEFAULT_PLANS = [
    {"code": "free", "name": "Free", "price": 0.0, "description": "Everything you need to build and check a resume.",
     "features": ["5 resumes", "20 job matches a month", "5 tailored versions a month", "Unlimited PDF downloads", "Interview practice"],
     "limits": {"resumes": 5, "job_matches": 20, "tailored": 5}},
    {"code": "pro", "name": "Pro", "price": 9.0, "description": "For an active job search.",
     "features": ["Unlimited resumes", "Unlimited job matches", "Unlimited tailored versions", "AI features when they launch"],
     "limits": {"resumes": None, "job_matches": None, "tailored": None}},
]
LABELS = {"resumes": "resumes", "job_matches": "job matches a month", "tailored": "tailored versions a month"}
STATUS = {"active": "active", "trialing": "active", "past_due": "past_due", "unpaid": "unpaid", "incomplete": "incomplete",
          "incomplete_expired": "expired", "canceled": "cancelled", "paused": "paused"}


def ensure_plans(db: Session) -> None:
    """Create the catalogue once. Existing rows are left alone so prices can be managed in the database."""
    known = {c for c, in db.query(SubscriptionPlan.code).all()}
    for p in DEFAULT_PLANS:
        if p["code"] not in known:
            db.add(SubscriptionPlan(**p, duration_days=30, duration_months=1, is_active=True,
                                    stripe_price_id=settings.STRIPE_PRO_PRICE_ID if p["code"] == "pro" else None))
    try:
        db.commit()
    except IntegrityError:      # another worker created them at the same moment
        db.rollback()


def plan_dict(p: SubscriptionPlan) -> Dict[str, Any]:
    price_id = p.stripe_price_id or (settings.STRIPE_PRO_PRICE_ID if p.code == "pro" else None)
    features = p.features if isinstance(p.features, list) else [f.strip() for f in str(p.features or "").split(",") if f.strip()]
    return {"id": p.id, "code": p.code, "name": p.name, "description": p.description, "price": p.price, "features": features, "limits": p.limits or {},
            "purchasable": bool(p.price and price_id and settings.STRIPE_SECRET_KEY)}


def current(db: Session, user: User):
    """(subscription or None, plan)."""
    sub = db.query(UserSubscription).filter(UserSubscription.user_id == user.id, UserSubscription.status.in_(("active", "past_due"))) \
        .order_by(UserSubscription.id.desc()).first()
    if sub and sub.plan:
        return sub, sub.plan
    ensure_plans(db)
    return None, db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "free").first()


def usage(db: Session, user: User) -> Dict[str, int]:
    since = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    count = lambda kind: db.query(UsageEvent).filter(UsageEvent.user_id == user.id, UsageEvent.kind == kind, UsageEvent.created_at >= since).count()
    return {"resumes": db.query(Resume).filter(Resume.user_id == user.id).count(), "job_matches": count("job_matches"), "tailored": count("tailored")}


def require_quota(db: Session, user: User, kind: str, use: bool = False) -> None:
    """402 when the plan's limit is reached. `use` records one use of a metered feature."""
    _, plan = current(db, user)
    limit = (plan.limits or {}).get(kind) if plan else None
    if limit is not None and usage(db, user)[kind] >= limit:
        raise HTTPException(402, f"Your {plan.name} plan includes {limit} {LABELS[kind]}. Upgrade to continue.")
    if use:
        db.add(UsageEvent(user_id=user.id, kind=kind))
        db.commit()


def _client() -> None:
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(503, "Payments are not set up yet.")
    stripe.api_key = settings.STRIPE_SECRET_KEY


def _customer(db: Session, user: User) -> str:
    if not user.stripe_customer_id:
        user.stripe_customer_id = stripe.Customer.create(email=user.email, metadata={"user_id": str(user.id)}).id
        db.commit()
    return user.stripe_customer_id


def checkout(db: Session, user: User, code: str) -> str:
    _client()
    ensure_plans(db)
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == code, SubscriptionPlan.is_active.is_(True)).first()
    if plan is None or not plan.price:
        raise HTTPException(404, "Plan not found")
    price = plan.stripe_price_id or settings.STRIPE_PRO_PRICE_ID
    if not price:
        raise HTTPException(503, "This plan cannot be bought yet: its price is not set up.")
    if current(db, user)[0]:
        raise HTTPException(409, "You already have a subscription. Use “Manage billing” to change it.")
    try:
        session = stripe.checkout.Session.create(
            mode="subscription", customer=_customer(db, user), line_items=[{"price": price, "quantity": 1}],
            success_url=f"{settings.APP_URL}/app/billing?checkout=success", cancel_url=f"{settings.APP_URL}/app/billing?checkout=cancelled",
            client_reference_id=str(user.id), subscription_data={"metadata": {"user_id": str(user.id), "plan": code}})
        return session.url
    except stripe.error.StripeError as exc:
        logger.error(f"Stripe checkout failed for user {user.id}: {type(exc).__name__}")
        raise HTTPException(502, "The payment provider did not respond. Please try again.")


def portal(user: User) -> str:
    _client()
    if not user.stripe_customer_id:
        raise HTTPException(404, "There is no billing account yet.")
    try:
        return stripe.billing_portal.Session.create(customer=user.stripe_customer_id, return_url=f"{settings.APP_URL}/app/billing").url
    except stripe.error.StripeError as exc:
        logger.error(f"Stripe portal failed for user {user.id}: {type(exc).__name__}")
        raise HTTPException(502, "The payment provider did not respond. Please try again.")


def apply_event(db: Session, event: Dict[str, Any]) -> bool:
    """Apply a verified webhook event once. False when it was already applied."""
    if db.get(StripeEvent, event["id"]):
        return False
    db.add(StripeEvent(id=event["id"], type=event["type"]))
    obj = event["data"]["object"]
    if event["type"].startswith("customer.subscription."):
        _sync(db, obj, deleted=event["type"].endswith("deleted"))
    elif event["type"] in ("invoice.paid", "invoice.payment_failed") and obj.get("subscription"):
        sub = _find(db, obj["subscription"])
        if sub and sub.status not in ("cancelled", "expired"):
            sub.status = "active" if event["type"] == "invoice.paid" else "past_due"
            if sub.status == "past_due":
                db.flush()
                notify(db, sub.user_id, "Payment failed", "Your last payment did not go through. Please update your card.", "warning", "/app/billing")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def _find(db: Session, stripe_id: str) -> Optional[UserSubscription]:
    return db.query(UserSubscription).filter(UserSubscription.stripe_subscription_id == stripe_id).first()


def _sync(db: Session, obj: Dict[str, Any], deleted: bool) -> None:
    sub = _find(db, obj["id"])
    if sub is None:
        user = db.query(User).filter(User.stripe_customer_id == obj.get("customer")).first()
        items = ((obj.get("items") or {}).get("data")) or []
        price = items[0]["price"]["id"] if items else None
        ensure_plans(db)
        plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.stripe_price_id == price).first() if price else None
        if plan is None and price and price == settings.STRIPE_PRO_PRICE_ID:
            plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "pro").first()
        if user is None or plan is None:
            logger.warning("Stripe subscription event for an unknown customer or price was ignored")
            return
        sub = UserSubscription(user_id=user.id, plan_id=plan.id, stripe_subscription_id=obj["id"], start_date=datetime.utcnow())
        db.add(sub)
    sub.status = "cancelled" if deleted else STATUS.get(obj.get("status"), obj.get("status"))
    sub.is_active = sub.status == "active"
    sub.cancel_at_period_end = bool(obj.get("cancel_at_period_end"))
    end = obj.get("current_period_end")
    sub.end_date = datetime.utcfromtimestamp(end) if end else (sub.end_date or datetime.utcnow() + timedelta(days=30))
