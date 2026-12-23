import json

import pytest
import stripe
from fastapi.testclient import TestClient

from app.db.dependencies import get_db
from app.main import app
from app.services.stripe_webhook_service import StripeWebhookService


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_webhook_requires_signature_header(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.webhooks.settings.stripe_webhook_secret", "whsec_test"
    )
    response = client.post("/webhooks/stripe", content=b"{}")
    assert response.status_code == 400


def test_webhook_rejects_invalid_signature(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.webhooks.settings.stripe_webhook_secret", "whsec_test"
    )

    def reject_signature(**kwargs):
        raise ValueError("Invalid signature")

    monkeypatch.setattr(stripe.Webhook, "construct_event", reject_signature)
    response = client.post(
        "/webhooks/stripe",
        content=b"{}",
        headers={"Stripe-Signature": "invalid"},
    )
    assert response.status_code == 400


def test_webhook_persists_supported_event(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.webhooks.settings.stripe_webhook_secret", "whsec_test"
    )
    event_data = {
        "id": "evt_test_checkout",
        "type": "checkout.session.completed",
        "data": {"object": {"id": "cs_test"}},
    }

    recorded = {}

    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda **kwargs: None)

    def record_event(db, payload):
        recorded["payload"] = payload
        return False

    monkeypatch.setattr(StripeWebhookService, "record_event", record_event)
    response = client.post(
        "/webhooks/stripe",
        content=json.dumps(event_data).encode("utf-8"),
        headers={"Stripe-Signature": "valid"},
    )

    assert response.status_code == 200
    assert response.json() == {"received": True, "duplicate": False}
    assert recorded["payload"]["id"] == "evt_test_checkout"


def test_webhook_reports_duplicate_event(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.webhooks.settings.stripe_webhook_secret", "whsec_test"
    )
    event_data = {
        "id": "evt_already_seen",
        "type": "customer.subscription.updated",
        "data": {"object": {"id": "sub_test"}},
    }


    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda **kwargs: None)
    monkeypatch.setattr(
        StripeWebhookService, "record_event", lambda db, payload: True
    )

    response = client.post(
        "/webhooks/stripe",
        content=json.dumps(event_data).encode("utf-8"),
        headers={"Stripe-Signature": "valid"},
    )

    assert response.status_code == 200
    assert response.json() == {"received": True, "duplicate": True}


def test_webhook_ignores_unneeded_event_types(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.webhooks.settings.stripe_webhook_secret", "whsec_test"
    )
    event_data = {
        "id": "evt_unrelated",
        "type": "payment_intent.created",
        "data": {"object": {"id": "pi_test"}},
    }

    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda **kwargs: None)

    def should_not_be_called(db, payload):
        pytest.fail("Unsupported events should not be persisted.")

    monkeypatch.setattr(StripeWebhookService, "record_event", should_not_be_called)
    response = client.post(
        "/webhooks/stripe",
        content=json.dumps(event_data).encode("utf-8"),
        headers={"Stripe-Signature": "valid"},
    )

    assert response.status_code == 200
    assert response.json() == {"received": True, "ignored": True}


def test_webhook_returns_service_unavailable_without_secret(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.webhooks.settings.stripe_webhook_secret", None
    )
    response = client.post(
        "/webhooks/stripe",
        content=b"{}",
        headers={"Stripe-Signature": "valid"},
    )
    assert response.status_code == 503
