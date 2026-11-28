from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import stripe
from app.core.config import settings
from app.models.user import User, SubscriptionPlan, UserSubscription
from fastapi import HTTPException, status
import logging

logger = logging.getLogger(__name__)

stripe.api_key = settings.STRIPE_SECRET_KEY

# Stripe subscription status -> local status. Only "active" grants plan features.
_STRIPE_STATUS_MAP = {
    "active": "active",
    "trialing": "active",
    "past_due": "past_due",
    "unpaid": "unpaid",
    "incomplete": "incomplete",
    "incomplete_expired": "expired",
    "canceled": "cancelled",
    "paused": "paused",
}

class SubscriptionService:
    @staticmethod
    def get_active_plans(db: Session):
        return db.query(SubscriptionPlan).filter(SubscriptionPlan.is_active == True).all()

    @staticmethod
    def get_user_subscription(db: Session, user_id: int):
        subscription = db.query(UserSubscription).filter(
            UserSubscription.user_id == user_id,
            UserSubscription.status == "active"
        ).first()

        if not subscription:
            return None, None

        plan = db.query(SubscriptionPlan).filter(
            SubscriptionPlan.id == subscription.plan_id
        ).first()

        return subscription, plan

    @staticmethod
    def create_subscription(db: Session, user: User, plan_id: int):
        if not settings.STRIPE_SECRET_KEY:
            raise HTTPException(status_code=503, detail="Payments are not configured")

        plan = db.query(SubscriptionPlan).filter(
            SubscriptionPlan.id == plan_id,
            SubscriptionPlan.is_active == True
        ).first()

        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")

        # Check if user already has active subscription
        existing = db.query(UserSubscription).filter(
            UserSubscription.user_id == user.id,
            UserSubscription.status == "active"
        ).first()

        if existing:
            raise HTTPException(status_code=400, detail="User already has active subscription")

        try:
            # Check if user has stripe_customer_id, create if not
            if not user.stripe_customer_id:
                customer = stripe.Customer.create(email=user.email)
                user.stripe_customer_id = customer.id
                db.add(user)
                db.commit()

            stripe_subscription = stripe.Subscription.create(
                customer=user.stripe_customer_id,
                items=[{"price": plan.stripe_price_id}],
                expand=["latest_invoice.payment_intent"]
            )

            # Record the subscription with Stripe's status. It only becomes "active"
            # once Stripe confirms payment (see handle_stripe_event / the webhook).
            end_date = datetime.now() + timedelta(days=plan.duration_days)
            subscription = UserSubscription(
                user_id=user.id,
                plan_id=plan.id,
                start_date=datetime.now().isoformat(),
                end_date=end_date.isoformat(),
                status=_STRIPE_STATUS_MAP.get(stripe_subscription.status, stripe_subscription.status),
                stripe_subscription_id=stripe_subscription.id
            )

            db.add(subscription)
            db.commit()
            db.refresh(subscription)

            client_secret = None
            invoice = getattr(stripe_subscription, "latest_invoice", None)
            payment_intent = getattr(invoice, "payment_intent", None) if invoice else None
            if payment_intent:
                client_secret = payment_intent.client_secret

            return {
                "subscription_id": subscription.id,
                "status": subscription.status,
                "client_secret": client_secret
            }
        except HTTPException:
            raise
        except Exception as e:
            db.rollback()
            logger.error(f"Stripe subscription creation failed for user {user.id}: {e}", exc_info=True)
            raise HTTPException(status_code=502, detail="Payment provider error. Please try again.")

    @staticmethod
    def handle_stripe_event(db: Session, event) -> None:
        """Apply a verified Stripe webhook event to local subscription state."""
        event_type = event["type"]
        obj = event["data"]["object"]

        if event_type.startswith("customer.subscription."):
            stripe_subscription_id = obj.get("id")
            stripe_status = obj.get("status")
        elif event_type in ("invoice.paid", "invoice.payment_failed"):
            stripe_subscription_id = obj.get("subscription")
            stripe_status = "active" if event_type == "invoice.paid" else "past_due"
        else:
            return  # Not an event we act on

        if not stripe_subscription_id:
            return

        subscription = db.query(UserSubscription).filter(
            UserSubscription.stripe_subscription_id == stripe_subscription_id
        ).first()
        if not subscription:
            logger.warning(f"Stripe event {event_type} for unknown subscription {stripe_subscription_id}")
            return

        new_status = _STRIPE_STATUS_MAP.get(stripe_status, stripe_status)
        if event_type == "customer.subscription.deleted":
            new_status = "cancelled"

        if new_status and subscription.status != new_status:
            logger.info(f"Subscription {subscription.id}: {subscription.status} -> {new_status} ({event_type})")
            subscription.status = new_status
            db.commit()
