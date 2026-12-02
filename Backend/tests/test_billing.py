"""Stripe is replaced at the network edge; webhook signatures are real."""
import json
import time
import uuid

import pytest
import stripe

from app.core.config import settings
from app.models import SubscriptionPlan, User, UserSubscription

SECRET = "whsec_test"


@pytest.fixture
def stripe_on(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setattr(settings, "STRIPE_PRO_PRICE_ID", "price_pro")
    monkeypatch.setattr(stripe.Customer, "create", lambda **k: type("C", (), {"id": "cus_" + k["metadata"]["user_id"]}))
    calls = []
    monkeypatch.setattr(stripe.checkout.Session, "create", lambda **k: calls.append(k) or type("S", (), {"url": "https://checkout.stripe.test/s"}))
    monkeypatch.setattr(stripe.billing_portal.Session, "create", lambda **k: type("S", (), {"url": "https://portal.stripe.test/s"}))
    return calls


def send(client, kind, obj, event_id=None, secret=SECRET):
    body = json.dumps({"id": event_id or f"evt_{uuid.uuid4().hex}", "object": "event", "type": kind, "data": {"object": obj}})
    t = int(time.time())
    sig = stripe.WebhookSignature._compute_signature(f"{t}.{body}", secret)
    return client.post("/api/subscriptions/webhook", content=body, headers={"stripe-signature": f"t={t},v1={sig}"})


def sub(user, status="active", **kw):
    return {"id": f"sub_{user.id}", "object": "subscription", "customer": f"cus_{user.id}", "status": status, "current_period_end": int(time.time()) + 86400 * 30,
            "items": {"data": [{"price": {"id": "price_pro"}}]}, **kw}


def test_nothing_is_simulated_without_keys(user, client):
    assert client.get("/api/subscriptions/plans").json()["payments_available"] is False
    assert user.post("/api/subscriptions/checkout", json={"plan": "pro"}).status_code == 503
    assert user.post("/api/subscriptions/portal").status_code == 503
    assert client.post("/api/subscriptions/webhook", content="{}").status_code == 503
    assert user.get("/api/subscriptions/my").json()["plan"]["code"] == "free"


def test_checkout_then_webhook_activates_once(user, client, stripe_on, db):
    assert user.post("/api/subscriptions/checkout", json={"plan": "pro"}).json()["url"].startswith("https://checkout")
    assert stripe_on[0]["mode"] == "subscription" and stripe_on[0]["line_items"][0]["price"] == "price_pro"
    assert user.get("/api/subscriptions/my").json()["plan"]["code"] == "free"          # coming back from checkout proves nothing
    assert send(client, "customer.subscription.created", sub(user), "evt_1").json()["applied"] is True
    assert send(client, "customer.subscription.created", sub(user), "evt_1").json()["applied"] is False
    assert db.query(UserSubscription).filter_by(user_id=user.id).count() == 1
    me = user.get("/api/subscriptions/my").json()
    assert me["plan"]["code"] == "pro" and me["subscription"]["status"] == "active" and me["can_manage"]
    assert user.post("/api/subscriptions/checkout", json={"plan": "pro"}).status_code == 409
    assert user.post("/api/subscriptions/portal").json()["url"].startswith("https://portal")
    send(client, "customer.subscription.updated", sub(user, cancel_at_period_end=True))
    assert user.get("/api/subscriptions/my").json()["subscription"]["cancel_at_period_end"] is True
    send(client, "customer.subscription.deleted", sub(user, "canceled"))
    assert user.get("/api/subscriptions/my").json()["plan"]["code"] == "free"


def test_failed_payment_warns(user, client, stripe_on):
    user.post("/api/subscriptions/checkout", json={"plan": "pro"})
    send(client, "customer.subscription.created", sub(user))
    send(client, "invoice.payment_failed", {"object": "invoice", "subscription": f"sub_{user.id}"})
    assert user.get("/api/subscriptions/my").json()["subscription"]["status"] == "past_due"
    assert user.get("/api/notifications").json()[0]["title"] == "Payment failed"


@pytest.mark.parametrize("secret", ["whsec_wrong", ""])
def test_forged_webhooks_are_refused(user, client, stripe_on, secret):
    assert send(client, "customer.subscription.created", sub(user), secret=secret).status_code == 400


def test_unknown_customer_or_price_is_ignored(user, client, stripe_on, db):
    send(client, "customer.subscription.created", {**sub(user), "customer": "cus_nobody"})
    user.post("/api/subscriptions/checkout", json={"plan": "pro"})
    send(client, "customer.subscription.created", {**sub(user), "items": {"data": [{"price": {"id": "price_other"}}]}})
    assert db.query(UserSubscription).filter_by(user_id=user.id).count() == 0


def test_account_with_running_subscription_cannot_be_deleted(user, client, stripe_on):
    user.post("/api/subscriptions/checkout", json={"plan": "pro"})
    send(client, "customer.subscription.created", sub(user))
    assert user.post("/api/auth/delete-account", json={"password": user.password}).status_code == 409


def test_quota(user, client, db, stripe_on):
    plan = db.query(SubscriptionPlan).filter_by(code="free").one()
    old = plan.limits
    plan.limits = {"resumes": 1, "job_matches": 1, "tailored": 0}
    db.commit()
    try:
        rid = user.upload()["id"]
        r = user.post("/api/resumes", json={"document": {}})
        assert r.status_code == 402 and "Upgrade" in r.json()["detail"]
        jd = {"job_description": "Python, SQL and Power BI are required, and so is Tableau for this role."}
        assert user.post(f"/api/resumes/{rid}/match", json=jd).status_code == 200
        assert user.post(f"/api/resumes/{rid}/match", json=jd).status_code == 402
        assert user.post(f"/api/resumes/{rid}/tailor", json={**jd, "save": True}).status_code == 402
        db.get(User, user.id).stripe_customer_id = f"cus_{user.id}"
        db.commit()
        send(client, "customer.subscription.created", sub(user))
        assert user.post(f"/api/resumes/{rid}/match", json=jd).status_code == 200
    finally:
        plan.limits = old
        db.commit()
