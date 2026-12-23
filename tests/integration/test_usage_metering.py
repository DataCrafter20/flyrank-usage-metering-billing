import math
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db.session import SessionLocal
from app.main import app
from app.models import Plan, Subscription, Tenant, UsageEvent
from app.services.tenant_service import TenantService


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def customer_factory():
    tenant_ids = []

    def create_customer():
        with SessionLocal() as db:
            tenant, api_key = TenantService.create_tenant(
                db,
                f"Metering Test {uuid4()}",
            )
            tenant_id = tenant.id

        tenant_ids.append(tenant_id)
        return {
            "tenant_id": tenant_id,
            "api_key": api_key,
        }

    yield create_customer

    # Remove only the temporary tenants created by this test.
    with SessionLocal() as db:
        for tenant_id in tenant_ids:
            db.execute(
                delete(Tenant).where(Tenant.id == tenant_id)
            )
        db.commit()


def make_headers(api_key, idempotency_key):
    return {
        "Authorization": f"Bearer {api_key}",
        "Idempotency-Key": idempotency_key,
    }


def seed_usage_events(tenant_id, events):
    with SessionLocal() as db:
        for event_data in events:
            db.add(
                UsageEvent(
                    tenant_id=tenant_id,
                    usage_type="api_call",
                    quantity=1,
                    idempotency_key=f"seed-{uuid4()}",
                    request_hash="0" * 64,
                    **event_data,
                )
            )

        db.commit()


def count_usage_events(tenant_id):
    with SessionLocal() as db:
        return db.scalar(
            select(func.count())
            .select_from(UsageEvent)
            .where(UsageEvent.tenant_id == tenant_id)
        )


def test_generate_creates_one_usage_event(client, customer_factory):
    customer = customer_factory()

    response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "request-001"),
        json={"prompt": "Explain what FlyRank does."},
    )

    assert response.status_code == 200
    assert response.json()["plan"] == "Free"
    assert response.json()["usage"]["total_tokens"] > 0
    assert count_usage_events(customer["tenant_id"]) == 1


def test_same_idempotency_key_returns_original_response(
    client,
    customer_factory,
):
    customer = customer_factory()
    headers = make_headers(customer["api_key"], "request-002")
    body = {"prompt": "Generate a short explanation."}

    first_response = client.post(
        "/generate",
        headers=headers,
        json=body,
    )
    second_response = client.post(
        "/generate",
        headers=headers,
        json=body,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert (
        first_response.json()["event_id"]
        == second_response.json()["event_id"]
    )
    assert count_usage_events(customer["tenant_id"]) == 1


def test_reusing_idempotency_key_with_different_payload_returns_409(
    client,
    customer_factory,
):
    customer = customer_factory()
    headers = make_headers(customer["api_key"], "request-003")

    first_response = client.post(
        "/generate",
        headers=headers,
        json={"prompt": "First prompt"},
    )
    second_response = client.post(
        "/generate",
        headers=headers,
        json={"prompt": "A different prompt"},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 409
    assert count_usage_events(customer["tenant_id"]) == 1


def test_different_tenants_can_use_the_same_idempotency_key(
    client,
    customer_factory,
):
    first_customer = customer_factory()
    second_customer = customer_factory()

    first_response = client.post(
        "/generate",
        headers=make_headers(first_customer["api_key"], "shared-key"),
        json={"prompt": "First tenant request"},
    )
    second_response = client.post(
        "/generate",
        headers=make_headers(second_customer["api_key"], "shared-key"),
        json={"prompt": "Second tenant request"},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert (
        first_response.json()["event_id"]
        != second_response.json()["event_id"]
    )
    assert count_usage_events(first_customer["tenant_id"]) == 1
    assert count_usage_events(second_customer["tenant_id"]) == 1


def test_api_call_quota_allows_exact_limit_and_rejects_next_call(
    client,
    customer_factory,
):
    customer = customer_factory()

    # Seed 999 calls. The next request should reach the Free limit of 1,000.
    seed_usage_events(
        customer["tenant_id"],
        [{} for _ in range(999)],
    )

    allowed_response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "quota-allowed"),
        json={"prompt": "One more call"},
    )
    rejected_response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "quota-rejected"),
        json={"prompt": "This call should be rejected"},
    )

    assert allowed_response.status_code == 200
    assert rejected_response.status_code == 429
    assert "quota" in str(rejected_response.json()["detail"]).lower()
    assert count_usage_events(customer["tenant_id"]) == 1_000


def test_token_quota_allows_exact_limit_and_rejects_next_request(
    client,
    customer_factory,
):
    customer = customer_factory()

    prompt = "x"
    output = f"FlyRank demo response for: {prompt}"

    input_tokens = max(1, math.ceil(len(prompt) / 4))
    output_tokens = max(1, math.ceil(len(output) / 4))
    requested_tokens = input_tokens + output_tokens

    # Seed usage so this request lands exactly on the 100,000-token limit.
    seed_usage_events(
        customer["tenant_id"],
        [
            {
                "input_tokens": 100_000 - requested_tokens,
                "cached_input_tokens": 0,
                "output_tokens": 0,
                "reasoning_tokens": 0,
                "cost_microusd": 0,
            }
        ],
    )

    allowed_response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "tokens-allowed"),
        json={"prompt": prompt},
    )
    rejected_response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "tokens-rejected"),
        json={"prompt": prompt},
    )

    assert allowed_response.status_code == 200
    assert allowed_response.json()["usage"]["total_tokens"] == requested_tokens
    assert rejected_response.status_code == 429
    assert "token" in str(rejected_response.json()["detail"]).lower()
    assert count_usage_events(customer["tenant_id"]) == 2

def test_generate_stores_separate_cost_components(
    client,
    customer_factory,
):
    customer = customer_factory()

    response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "cost-breakdown"),
        json={"prompt": "Explain usage metering."},
    )

    assert response.status_code == 200

    with SessionLocal() as db:
        event = db.scalar(
            select(UsageEvent).where(
                UsageEvent.tenant_id == customer["tenant_id"],
                UsageEvent.idempotency_key == "cost-breakdown",
            )
        )

        assert event is not None
        assert event.api_cost_microusd == 1_000
        assert event.ai_token_cost_microusd > 0
        assert event.cost_microusd == (
            event.api_cost_microusd
            + event.ai_token_cost_microusd
        )


def test_usage_report_returns_persisted_cost_breakdown(
    client,
    customer_factory,
):
    customer = customer_factory()

    generation_response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "usage-report"),
        json={"prompt": "Test the usage report."},
    )

    assert generation_response.status_code == 200

    usage_response = client.get(
        "/usage",
        headers={"Authorization": f"Bearer {customer['api_key']}"},
    )

    assert usage_response.status_code == 200

    report = usage_response.json()

    with SessionLocal() as db:
        event = db.scalar(
            select(UsageEvent).where(
                UsageEvent.tenant_id == customer["tenant_id"],
                UsageEvent.idempotency_key == "usage-report",
            )
        )

        assert event is not None

        assert report["api_calls_used"] == 1
        assert report["api_usage_cost_microusd"] == (
            event.api_cost_microusd
        )
        assert report["ai_token_cost_microusd"] == (
            event.ai_token_cost_microusd
        )
        assert report["total_cost_microusd"] == event.cost_microusd

        assert report["total_cost_microusd"] == (
            report["api_usage_cost_microusd"]
            + report["ai_token_cost_microusd"]
        )


def test_usage_report_is_isolated_between_tenants(
    client,
    customer_factory,
):
    first_customer = customer_factory()
    second_customer = customer_factory()

    generation_response = client.post(
        "/generate",
        headers=make_headers(first_customer["api_key"], "tenant-isolation"),
        json={"prompt": "First tenant usage."},
    )

    assert generation_response.status_code == 200

    first_report = client.get(
        "/usage",
        headers={
            "Authorization": f"Bearer {first_customer['api_key']}"
        },
    )

    second_report = client.get(
        "/usage",
        headers={
            "Authorization": f"Bearer {second_customer['api_key']}"
        },
    )

    assert first_report.status_code == 200
    assert second_report.status_code == 200

    assert first_report.json()["api_calls_used"] == 1
    assert second_report.json()["api_calls_used"] == 0

    assert first_report.json()["total_cost_microusd"] > 0
    assert second_report.json()["total_cost_microusd"] == 0



@pytest.mark.parametrize("subscription_status", ["past_due", "unpaid", "canceled"])
def test_payment_required_for_lapsed_pro_subscription(
    client,
    customer_factory,
    subscription_status,
):
    customer = customer_factory()

    with SessionLocal() as db:
        pro_plan = db.scalar(select(Plan).where(Plan.name == "Pro"))
        assert pro_plan is not None

        db.add(
            Subscription(
                tenant_id=customer["tenant_id"],
                plan_id=pro_plan.id,
                status=subscription_status,
                stripe_subscription_id=f"sub_test_{uuid4().hex}",
            )
        )
        db.commit()

    response = client.post(
        "/generate",
        headers=make_headers(
            customer["api_key"],
            f"payment-required-{subscription_status}",
        ),
        json={"prompt": "Test payment-required subscription handling."},
    )

    assert response.status_code == 402
    assert subscription_status in response.json()["detail"]
    assert count_usage_events(customer["tenant_id"]) == 0


def test_active_pro_subscription_can_generate(
    client,
    customer_factory,
):
    customer = customer_factory()

    with SessionLocal() as db:
        pro_plan = db.scalar(select(Plan).where(Plan.name == "Pro"))
        assert pro_plan is not None

        db.add(
            Subscription(
                tenant_id=customer["tenant_id"],
                plan_id=pro_plan.id,
                status="active",
                stripe_subscription_id=f"sub_test_{uuid4().hex}",
            )
        )
        db.commit()

    response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "active-pro-request"),
        json={"prompt": "Test active Pro subscription handling."},
    )

    assert response.status_code == 200
    assert response.json()["plan"] == "Pro"
    assert count_usage_events(customer["tenant_id"]) == 1


def test_latest_lapsed_subscription_overrides_older_active_pro(
    client,
    customer_factory,
):
    customer = customer_factory()

    with SessionLocal() as db:
        pro_plan = db.scalar(select(Plan).where(Plan.name == "Pro"))
        assert pro_plan is not None

        older_active = Subscription(
            tenant_id=customer["tenant_id"],
            plan_id=pro_plan.id,
            status="active",
            stripe_subscription_id=f"sub_test_{uuid4().hex}",
        )
        db.add(older_active)
        db.flush()

        newer_canceled = Subscription(
            tenant_id=customer["tenant_id"],
            plan_id=pro_plan.id,
            status="canceled",
            stripe_subscription_id=f"sub_test_{uuid4().hex}",
        )
        db.add(newer_canceled)
        db.commit()

        # Ensure the test does not depend on database timestamp precision.
        db.refresh(older_active)
        db.refresh(newer_canceled)
        newer_canceled.created_at = older_active.created_at.replace(
            year=older_active.created_at.year + 1
        )
        db.commit()

    response = client.post(
        "/generate",
        headers=make_headers(customer["api_key"], "latest-canceled-request"),
        json={"prompt": "Test latest subscription precedence."},
    )

    assert response.status_code == 402
    assert "canceled" in response.json()["detail"]
    assert count_usage_events(customer["tenant_id"]) == 0
