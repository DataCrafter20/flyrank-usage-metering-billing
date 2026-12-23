import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import stripe
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    BackgroundJob,
    Plan,
    StripeEvent,
    Subscription,
    Tenant,
)

logger = logging.getLogger("flyrank.worker")

MAX_ATTEMPTS = 5
LEASE_TIMEOUT_SECONDS = 300
RETRY_BASE_SECONDS = 30
RETRY_MAX_SECONDS = 3600

SUPPORTED_STRIPE_EVENTS = {
    "checkout.session.completed",
    "customer.subscription.updated",
    "customer.subscription.deleted",
}


class WorkerError(Exception):
    pass


def retry_delay(attempt_count: int) -> int:
    """Return capped exponential retry delay in seconds."""
    return min(
        RETRY_BASE_SECONDS * (2 ** max(attempt_count - 1, 0)),
        RETRY_MAX_SECONDS,
    )


def _plain(value):
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if hasattr(value, "to_dict_recursive"):
        return value.to_dict_recursive()
    try:
        return dict(value)
    except (TypeError, ValueError) as error:
        raise WorkerError(
            "Unable to convert Stripe response into a dictionary."
        ) from error


class StripeSubscriptionSynchronizer:

    @staticmethod
    def retrieve_subscription(subscription_id: str) -> dict:
        if not settings.stripe_secret_key:
            raise WorkerError("Stripe secret key is not configured.")

        client = stripe.StripeClient(settings.stripe_secret_key)
        result = client.v1.subscriptions.retrieve(subscription_id)
        return _plain(result)

    @staticmethod
    def sync(
        db: Session,
        subscription_data: dict,
        tenant_id: str | None = None,
        plan_id: str | None = None,
    ) -> None:
        metadata = subscription_data.get("metadata") or {}

        subscription_tenant_id = metadata.get("tenant_id")
        subscription_plan_id = metadata.get("plan_id")

        if (
            tenant_id
            and subscription_tenant_id
            and str(tenant_id) != str(subscription_tenant_id)
        ):
            raise WorkerError(
                "Checkout tenant metadata conflicts with subscription metadata."
            )

        if (
            plan_id
            and subscription_plan_id
            and str(plan_id) != str(subscription_plan_id)
        ):
            raise WorkerError(
                "Checkout plan metadata conflicts with subscription metadata."
            )

        resolved_tenant_id = tenant_id or subscription_tenant_id
        resolved_plan_id = plan_id or subscription_plan_id

        if not resolved_tenant_id or not resolved_plan_id:
            raise WorkerError(
                "Stripe subscription is missing tenant or plan metadata."
            )

        try:
            tenant_uuid = UUID(str(resolved_tenant_id))
            plan_uuid = UUID(str(resolved_plan_id))
        except (ValueError, TypeError) as error:
            raise WorkerError("Stripe subscription metadata is invalid.") from error

        tenant = db.query(Tenant).filter(
            Tenant.id == tenant_uuid,
            Tenant.is_active.is_(True),
        ).first()

        if tenant is None:
            raise WorkerError(
                "The subscription references a missing or inactive tenant."
            )

        plan = db.query(Plan).filter(
            Plan.id == plan_uuid,
            Plan.is_active.is_(True),
        ).first()

        if plan is None:
            raise WorkerError("The subscription references an inactive plan.")

        subscription_id = subscription_data.get("id")
        customer_id = subscription_data.get("customer")
        status = subscription_data.get("status")

        if not subscription_id or not status:
            raise WorkerError("Stripe returned an incomplete subscription.")

        existing = db.query(Subscription).filter(
            Subscription.stripe_subscription_id == subscription_id
        ).first()

        if existing is not None and existing.tenant_id != tenant_uuid:
            raise WorkerError(
                "Stripe subscription tenant does not match the stored tenant."
            )

        def epoch_datetime(value):
            if value is None:
                return None
            return datetime.fromtimestamp(value, tz=UTC)

        # Stripe may expose billing periods on subscription items
        # instead of the top-level subscription object.
        def get_period_value(field):
            value = subscription_data.get(field)
            if value is not None:
                return value

            items = (subscription_data.get("items") or {}).get("data") or []
            for item in items:
                value = item.get(field)
                if value is not None:
                    return value

            return None

        period_start = epoch_datetime(get_period_value("current_period_start"))
        period_end = epoch_datetime(get_period_value("current_period_end"))

        if period_start and period_end and period_end <= period_start:
            raise WorkerError("Stripe returned an invalid billing period.")

        if existing is None:
            existing = Subscription(
                tenant_id=tenant_uuid,
                stripe_subscription_id=subscription_id,
            )
            db.add(existing)

        existing.plan_id = plan.id
        existing.stripe_customer_id = customer_id
        existing.status = status
        existing.current_period_start = period_start
        existing.current_period_end = period_end


class BackgroundJobWorker:

    @staticmethod
    def claim_job(db: Session) -> BackgroundJob | None:
        now = datetime.now(UTC)
        stale_before = now - timedelta(seconds=LEASE_TIMEOUT_SECONDS)

        eligible = or_(
            and_(
                BackgroundJob.status == "pending",
                or_(
                    BackgroundJob.next_retry_at.is_(None),
                    BackgroundJob.next_retry_at <= now,
                ),
            ),
            and_(
                BackgroundJob.status == "running",
                or_(
                    BackgroundJob.locked_at.is_(None),
                    BackgroundJob.locked_at <= stale_before,
                ),
            ),
        )

        try:
            job = (
                db.query(BackgroundJob)
                .filter(eligible)
                .order_by(BackgroundJob.created_at)
                .with_for_update(skip_locked=True)
                .first()
            )

            if job is None:
                db.rollback()
                return None

            job.status = "running"
            job.locked_at = now
            job.attempt_count += 1
            db.commit()
            db.refresh(job)
            return job

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def process_stripe_event(db: Session, event_id: str) -> None:
        event = db.query(StripeEvent).filter(
            StripeEvent.stripe_event_id == event_id
        ).with_for_update().first()

        if event is None:
            raise WorkerError("The referenced Stripe event does not exist.")

        if event.processing_status == "processed":
            return

        if event.event_type not in SUPPORTED_STRIPE_EVENTS:
            raise WorkerError(
                f"Unsupported Stripe event type: {event.event_type}"
            )

        event.processing_status = "processing"
        event.attempt_count += 1
        db.flush()

        event_object = event.payload.get("data", {}).get("object", {})

        if event.event_type == "checkout.session.completed":
            subscription_id = event_object.get("subscription")
            metadata = event_object.get("metadata") or {}
            tenant_id = metadata.get("tenant_id") or event_object.get(
                "client_reference_id"
            )
            plan_id = metadata.get("plan_id")
        else:
            subscription_id = event_object.get("id")
            tenant_id = None
            plan_id = None

        if not subscription_id:
            raise WorkerError("Stripe event has no subscription ID.")

        current = StripeSubscriptionSynchronizer.retrieve_subscription(
            subscription_id
        )

        StripeSubscriptionSynchronizer.sync(
            db,
            current,
            tenant_id=tenant_id,
            plan_id=plan_id,
        )

        event.processing_status = "processed"
        event.processed_at = datetime.now(UTC)
        event.last_error = None

    @staticmethod
    def process_one(db: Session) -> bool:
        job = BackgroundJobWorker.claim_job(db)

        if job is None:
            return False

        job_id = job.id
        payload = job.payload or {}

        try:
            if job.job_type != "process_stripe_event":
                raise WorkerError(f"Unsupported job type: {job.job_type}")

            BackgroundJobWorker.process_stripe_event(
                db,
                payload["stripe_event_id"],
            )

            job.status = "completed"
            job.completed_at = datetime.now(UTC)
            job.locked_at = None
            job.next_retry_at = None
            job.last_error = None
            db.commit()

            logger.info("Background job completed: %s", job_id)
            return True

        except Exception as error:
            db.rollback()

            job = db.query(BackgroundJob).filter(
                BackgroundJob.id == job_id
            ).with_for_update().first()

            if job is None:
                logger.exception("Background job disappeared: %s", job_id)
                return True

            event = None
            if job.job_type == "process_stripe_event":
                event = db.query(StripeEvent).filter(
                    StripeEvent.stripe_event_id
                    == (job.payload or {}).get("stripe_event_id")
                ).with_for_update().first()

            error_message = str(error)[:2000]
            job.last_error = error_message
            job.locked_at = None

            if event is not None:
                # The event-processing transaction was rolled back.
                # Persist this failed attempt in the recovery transaction.
                event.attempt_count += 1
                event.last_error = error_message

            if job.attempt_count >= MAX_ATTEMPTS:
                job.status = "failed"
                job.next_retry_at = None

                if event is not None:
                    event.processing_status = "failed"

                event_payload = getattr(event, 'payload', {}) if event is not None else {}
                stripe_data = event_payload.get("data") or {}
                stripe_object = stripe_data.get("object") or {}
                metadata = stripe_object.get("metadata") or {}

                alert = {
                    "alert_type": "background_job_permanently_failed",
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "tenant_id": metadata.get("tenant_id"),
                    "attempt_count": job.attempt_count,
                    "max_attempts": MAX_ATTEMPTS,
                    "error": error_message,
                    "timestamp": datetime.now(UTC).isoformat(),
                }

                logger.exception(
                    "ALERT: %s",
                    json.dumps(alert, sort_keys=True),
                )
            else:
                job.status = "pending"
                job.next_retry_at = datetime.now(UTC) + timedelta(
                    seconds=retry_delay(job.attempt_count)
                )

                if event is not None:
                    event.processing_status = "queued"

                logger.warning(
                    "Background job failed; retry scheduled: %s",
                    job_id,
                )

            db.commit()
            return True
