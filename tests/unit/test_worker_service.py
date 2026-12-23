import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.models import BackgroundJob, Plan, StripeEvent, Subscription, Tenant
from app.workers.worker_service import (
    MAX_ATTEMPTS,
    BackgroundJobWorker,
    StripeSubscriptionSynchronizer,
    WorkerError,
    retry_delay,
)


@pytest.mark.parametrize(
    ("attempt", "expected"),
    [
        (1, 30),
        (2, 60),
        (3, 120),
        (4, 240),
        (5, 480),
        (8, 3600),
        (20, 3600),
    ],
)
def test_retry_delay_uses_capped_exponential_backoff(attempt, expected):
    assert retry_delay(attempt) == expected


def make_job(attempt_count=1):
    return SimpleNamespace(
        id=uuid4(),
        job_type="process_stripe_event",
        payload={"stripe_event_id": "evt_test"},
        status="running",
        attempt_count=attempt_count,
        locked_at=datetime.now(UTC),
        next_retry_at=None,
        last_error=None,
        completed_at=None,
    )


def configure_failure_queries(db, job, event):
    background_query = MagicMock()
    background_query.filter.return_value.with_for_update.return_value.first.return_value = job

    event_query = MagicMock()
    event_query.filter.return_value.with_for_update.return_value.first.return_value = event

    def query_side_effect(model):
        if model is BackgroundJob:
            return background_query
        if model is StripeEvent:
            return event_query
        raise AssertionError(f"Unexpected model queried: {model}")

    db.query.side_effect = query_side_effect


def test_claim_job_marks_job_running_and_increments_attempt():
    db = MagicMock()
    job = make_job(attempt_count=0)

    query = db.query.return_value
    query.filter.return_value.order_by.return_value.with_for_update.return_value.first.return_value = job

    claimed = BackgroundJobWorker.claim_job(db)

    assert claimed is job
    assert job.status == "running"
    assert job.attempt_count == 1
    assert job.locked_at is not None
    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(job)


def test_claim_job_returns_none_when_no_job_is_available():
    db = MagicMock()
    query = db.query.return_value
    query.filter.return_value.order_by.return_value.with_for_update.return_value.first.return_value = None

    result = BackgroundJobWorker.claim_job(db)

    assert result is None
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_process_one_marks_successful_job_completed(monkeypatch):
    db = MagicMock()
    job = make_job()

    monkeypatch.setattr(
        BackgroundJobWorker,
        "claim_job",
        staticmethod(lambda session: job),
    )
    monkeypatch.setattr(
        BackgroundJobWorker,
        "process_stripe_event",
        staticmethod(lambda session, event_id: None),
    )

    result = BackgroundJobWorker.process_one(db)

    assert result is True
    assert job.status == "completed"
    assert job.completed_at is not None
    assert job.locked_at is None
    assert job.next_retry_at is None
    assert job.last_error is None
    db.commit.assert_called_once()


def test_process_one_schedules_retry_after_processing_error(monkeypatch):
    db = MagicMock()
    job = make_job(attempt_count=1)
    event = SimpleNamespace(
        stripe_event_id="evt_test",
        processing_status="processing",
        attempt_count=1,
        last_error=None,
        payload={
            "data": {
                "object": {
                    "metadata": {"tenant_id": "tenant_test_123"}
                }
            }
        },
    )
    configure_failure_queries(db, job, event)

    monkeypatch.setattr(
        BackgroundJobWorker,
        "claim_job",
        staticmethod(lambda session: job),
    )

    def fail_processing(session, event_id):
        raise WorkerError("Temporary Stripe API failure")

    monkeypatch.setattr(
        BackgroundJobWorker,
        "process_stripe_event",
        staticmethod(fail_processing),
    )

    result = BackgroundJobWorker.process_one(db)

    assert result is True
    assert job.status == "pending"
    assert job.locked_at is None
    assert job.next_retry_at is not None
    assert job.last_error == "Temporary Stripe API failure"
    assert event.processing_status == "queued"
    assert event.attempt_count == 2
    assert event.last_error == "Temporary Stripe API failure"
    db.rollback.assert_called_once()
    db.commit.assert_called_once()


def test_process_one_marks_job_failed_after_max_attempts(monkeypatch, caplog):
    db = MagicMock()
    job = make_job(attempt_count=MAX_ATTEMPTS)
    event = SimpleNamespace(
        stripe_event_id="evt_test",
        processing_status="processing",
        attempt_count=MAX_ATTEMPTS,
        last_error=None,
        payload={
            "data": {
                "object": {
                    "metadata": {"tenant_id": "tenant_test_123"}
                }
            }
        },
    )
    configure_failure_queries(db, job, event)

    monkeypatch.setattr(
        BackgroundJobWorker,
        "claim_job",
        staticmethod(lambda session: job),
    )

    def fail_processing(session, event_id):
        raise WorkerError("Permanent processing failure")

    monkeypatch.setattr(
        BackgroundJobWorker,
        "process_stripe_event",
        staticmethod(fail_processing),
    )

    result = BackgroundJobWorker.process_one(db)

    assert result is True
    assert job.status == "failed"
    assert job.next_retry_at is None
    assert job.locked_at is None
    assert job.last_error == "Permanent processing failure"
    assert event.processing_status == "failed"
    assert event.last_error == "Permanent processing failure"
    alert_record = next(
        record for record in caplog.records
        if record.getMessage().startswith("ALERT:")
    )
    alert = json.loads(alert_record.getMessage().removeprefix("ALERT: "))

    assert alert["alert_type"] == "background_job_permanently_failed"
    assert alert["job_id"] == str(job.id)
    assert alert["job_type"] == "process_stripe_event"
    assert alert["tenant_id"] == "tenant_test_123"
    assert alert["attempt_count"] == MAX_ATTEMPTS
    assert alert["max_attempts"] == MAX_ATTEMPTS
    assert alert["error"] == "Permanent processing failure"
    datetime.fromisoformat(alert["timestamp"])
    assert alert_record.exc_info is not None
    db.rollback.assert_called_once()
    db.commit.assert_called_once()


def test_subscription_sync_creates_subscription_from_valid_metadata():
    db = MagicMock()
    tenant_id = uuid4()
    plan_id = uuid4()
    plan = SimpleNamespace(id=plan_id, is_active=True)

    tenant = SimpleNamespace(id=tenant_id, is_active=True)

    tenant_query = MagicMock()
    tenant_query.filter.return_value.first.return_value = tenant

    plan_query = MagicMock()
    plan_query.filter.return_value.first.return_value = plan

    subscription_query = MagicMock()
    subscription_query.filter.return_value.first.return_value = None

    def query_side_effect(model):
        if model is Tenant:
            return tenant_query
        if model is Plan:
            return plan_query
        if model is Subscription:
            return subscription_query
        raise AssertionError(f"Unexpected model queried: {model}")

    db.query.side_effect = query_side_effect

    added = []
    db.add.side_effect = added.append

    start = 1_700_000_000
    end = start + 30 * 24 * 60 * 60

    StripeSubscriptionSynchronizer.sync(
        db,
        {
            "id": "sub_test",
            "customer": "cus_test",
            "status": "active",
            "metadata": {
                "tenant_id": str(tenant_id),
                "plan_id": str(plan_id),
            },
            "current_period_start": start,
            "current_period_end": end,
        },
    )

    assert len(added) == 1
    subscription = added[0]
    assert isinstance(subscription, Subscription)
    assert subscription.tenant_id == tenant_id
    assert subscription.plan_id == plan_id
    assert subscription.stripe_subscription_id == "sub_test"
    assert subscription.stripe_customer_id == "cus_test"
    assert subscription.status == "active"
    assert subscription.current_period_start == datetime.fromtimestamp(
        start, tz=UTC
    )
    assert subscription.current_period_end == datetime.fromtimestamp(
        end, tz=UTC
    )


def test_subscription_sync_reads_billing_period_from_items():
    db = MagicMock()
    tenant_id = uuid4()
    plan_id = uuid4()

    tenant = SimpleNamespace(id=tenant_id, is_active=True)
    plan = SimpleNamespace(id=plan_id, is_active=True)

    tenant_query = MagicMock()
    tenant_query.filter.return_value.first.return_value = tenant

    plan_query = MagicMock()
    plan_query.filter.return_value.first.return_value = plan

    subscription_query = MagicMock()
    subscription_query.filter.return_value.first.return_value = None

    def query_side_effect(model):
        if model is Tenant:
            return tenant_query
        if model is Plan:
            return plan_query
        if model is Subscription:
            return subscription_query
        raise AssertionError(f"Unexpected model queried: {model}")

    db.query.side_effect = query_side_effect

    added = []
    db.add.side_effect = added.append

    start = 1_797_943_473
    end = 1_800_621_873

    StripeSubscriptionSynchronizer.sync(
        db,
        {
            "id": "sub_test_items",
            "customer": "cus_test",
            "status": "active",
            "metadata": {
                "tenant_id": str(tenant_id),
                "plan_id": str(plan_id),
            },
            "current_period_start": None,
            "current_period_end": None,
            "items": {
                "data": [
                    {
                        "id": "si_test",
                        "current_period_start": start,
                        "current_period_end": end,
                    }
                ]
            },
        },
    )

    assert len(added) == 1
    subscription = added[0]
    assert subscription.current_period_start == datetime.fromtimestamp(
        start, tz=UTC
    )
    assert subscription.current_period_end == datetime.fromtimestamp(
        end, tz=UTC
    )

def test_subscription_sync_rejects_missing_metadata():
    db = MagicMock()

    with pytest.raises(WorkerError, match="missing tenant or plan metadata"):
        StripeSubscriptionSynchronizer.sync(
            db,
            {
                "id": "sub_test",
                "status": "active",
                "metadata": {},
            },
        )

    db.query.assert_not_called()


def test_subscription_sync_rejects_invalid_metadata_uuid():
    db = MagicMock()

    with pytest.raises(WorkerError, match="metadata is invalid"):
        StripeSubscriptionSynchronizer.sync(
            db,
            {
                "id": "sub_test",
                "status": "active",
                "metadata": {
                    "tenant_id": "not-a-uuid",
                    "plan_id": str(uuid4()),
                },
            },
        )

    db.query.assert_not_called()


def test_subscription_sync_rejects_inactive_plan():
    db = MagicMock()
    tenant_query = MagicMock()
    tenant_query.filter.return_value.first.return_value = SimpleNamespace(
        id=uuid4(),
        is_active=True,
    )

    plan_query = MagicMock()
    plan_query.filter.return_value.first.return_value = None

    db.query.side_effect = lambda model: (
        tenant_query if model is Tenant else plan_query
    )

    with pytest.raises(WorkerError, match="inactive plan"):
        StripeSubscriptionSynchronizer.sync(
            db,
            {
                "id": "sub_test",
                "status": "active",
                "metadata": {
                    "tenant_id": str(tenant_query.filter.return_value.first.return_value.id),
                    "plan_id": str(uuid4()),
                },
            },
        )


def test_retrieve_subscription_uses_stripe_client(monkeypatch):
    from app.workers import worker_service

    expected = {
        "id": "sub_test",
        "status": "active",
    }
    fake_result = SimpleNamespace(to_dict_recursive=lambda: expected)
    fake_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda subscription_id: fake_result
            )
        )
    )

    monkeypatch.setattr(
        worker_service.settings,
        "stripe_secret_key",
        "sk_test_placeholder",
    )
    monkeypatch.setattr(
        worker_service.stripe,
        "StripeClient",
        lambda secret: fake_client,
    )

    result = StripeSubscriptionSynchronizer.retrieve_subscription("sub_test")

    assert result == expected


def test_process_stripe_event_retrieves_and_syncs_current_subscription(monkeypatch):
    db = MagicMock()
    tenant_id = str(uuid4())
    plan_id = str(uuid4())

    event = SimpleNamespace(
        stripe_event_id="evt_checkout",
        event_type="checkout.session.completed",
        payload={
            "data": {
                "object": {
                    "subscription": "sub_test",
                    "metadata": {
                        "tenant_id": tenant_id,
                        "plan_id": plan_id,
                    },
                }
            }
        },
        processing_status="queued",
        attempt_count=0,
        processed_at=None,
        last_error=None,
    )

    db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = event

    retrieved = {
        "id": "sub_test",
        "status": "active",
    }
    calls = {}

    monkeypatch.setattr(
        StripeSubscriptionSynchronizer,
        "retrieve_subscription",
        staticmethod(lambda subscription_id: retrieved),
    )

    def sync(session, data, tenant_id=None, plan_id=None):
        calls["data"] = data
        calls["tenant_id"] = tenant_id
        calls["plan_id"] = plan_id

    monkeypatch.setattr(
        StripeSubscriptionSynchronizer,
        "sync",
        staticmethod(sync),
    )

    BackgroundJobWorker.process_stripe_event(db, "evt_checkout")

    assert event.processing_status == "processed"
    assert event.attempt_count == 1
    assert event.processed_at is not None
    assert event.last_error is None
    assert calls["data"] == retrieved
    assert calls["tenant_id"] == tenant_id
    assert calls["plan_id"] == plan_id
    db.flush.assert_called_once()






@pytest.mark.parametrize(
    "event_type",
    [
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ],
)
def test_process_stripe_event_retrieves_and_syncs_subscription_lifecycle(
    monkeypatch,
    event_type,
):
    db = MagicMock()

    event = SimpleNamespace(
        stripe_event_id="evt_subscription_lifecycle",
        event_type=event_type,
        payload={
            "data": {
                "object": {
                    "id": "sub_test",
                }
            }
        },
        processing_status="queued",
        attempt_count=0,
        processed_at=None,
        last_error=None,
    )

    db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = event

    retrieved = {
        "id": "sub_test",
        "status": "active" if event_type.endswith("updated") else "canceled",
    }
    calls = {}

    def retrieve(subscription_id):
        calls["subscription_id"] = subscription_id
        return retrieved

    def sync(session, data, tenant_id=None, plan_id=None):
        calls["session"] = session
        calls["data"] = data
        calls["tenant_id"] = tenant_id
        calls["plan_id"] = plan_id

    monkeypatch.setattr(
        StripeSubscriptionSynchronizer,
        "retrieve_subscription",
        staticmethod(retrieve),
    )
    monkeypatch.setattr(
        StripeSubscriptionSynchronizer,
        "sync",
        staticmethod(sync),
    )

    BackgroundJobWorker.process_stripe_event(
        db,
        "evt_subscription_lifecycle",
    )

    assert calls["subscription_id"] == "sub_test"
    assert calls["session"] is db
    assert calls["data"] == retrieved
    assert calls["tenant_id"] is None
    assert calls["plan_id"] is None
    assert event.processing_status == "processed"
    assert event.attempt_count == 1
    assert event.processed_at is not None
    assert event.last_error is None
    db.flush.assert_called_once()
