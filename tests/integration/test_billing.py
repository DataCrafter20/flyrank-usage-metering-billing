from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_tenant
from app.db.dependencies import get_db
from app.main import app
from app.services.billing_service import (
    ActiveSubscriptionError,
    BillingService,
)


@pytest.fixture
def tenant():
    return SimpleNamespace(
        id=uuid4(),
        name="Billing Test Tenant",
        is_active=True,
    )


@pytest.fixture
def client(tenant):
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_current_tenant] = lambda: tenant

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_checkout_returns_stripe_session(client, monkeypatch):
    expected = {
        "session_id": "cs_test_example",
        "checkout_url": "https://checkout.stripe.com/test-session",
    }

    def fake_checkout(db, tenant_id, idempotency_key):
        assert idempotency_key == "checkout-test-001"
        return expected

    monkeypatch.setattr(
        BillingService,
        "create_checkout_session",
        staticmethod(fake_checkout),
    )

    response = client.post(
        "/billing/checkout",
        headers={"Idempotency-Key": "checkout-test-001"},
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_checkout_requires_idempotency_key(client):
    response = client.post("/billing/checkout")

    assert response.status_code == 422


def test_checkout_rejects_existing_subscription(client, monkeypatch):
    def fake_checkout(db, tenant_id, idempotency_key):
        raise ActiveSubscriptionError(
            "This tenant already has an active subscription."
        )

    monkeypatch.setattr(
        BillingService,
        "create_checkout_session",
        staticmethod(fake_checkout),
    )

    response = client.post(
        "/billing/checkout",
        headers={"Idempotency-Key": "checkout-test-002"},
    )

    assert response.status_code == 409


def test_subscription_endpoint_returns_free_plan(client, monkeypatch):
    expected = {
        "plan": "Free",
        "status": "free",
        "monthly_api_limit": 1000,
        "monthly_token_limit": 100000,
        "price_cents": 0,
        "currency": "usd",
        "current_period_start": None,
        "current_period_end": None,
    }

    monkeypatch.setattr(
        BillingService,
        "get_subscription",
        staticmethod(lambda db, tenant_id: expected),
    )

    response = client.get("/billing/subscription")

    assert response.status_code == 200
    assert response.json() == expected


def test_billing_routes_require_authentication():
    response = TestClient(app).get("/billing/subscription")

    assert response.status_code == 401
