from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import BackgroundJob, StripeEvent

SUPPORTED_STRIPE_EVENTS = {
    "checkout.session.completed",
    "customer.subscription.updated",
    "customer.subscription.deleted",
}


class StripeWebhookService:
    @staticmethod
    def record_event(db: Session, event_data: dict) -> bool:
        """Store a verified Stripe event and its job atomically."""
        event_id = event_data.get("id")
        event_type = event_data.get("type")

        if not event_id or not event_type:
            raise ValueError("Stripe event is missing its ID or type.")

        existing = (
            db.query(StripeEvent)
            .filter(StripeEvent.stripe_event_id == event_id)
            .first()
        )
        if existing is not None:
            return True

        db.add(
            StripeEvent(
                stripe_event_id=event_id,
                event_type=event_type,
                payload=event_data,
                processing_status="queued",
            )
        )

        try:
            db.flush()
            db.add(
                BackgroundJob(
                    job_type="process_stripe_event",
                    payload={"stripe_event_id": event_id},
                    status="pending",
                )
            )
            db.commit()
            return False
        except IntegrityError:
            db.rollback()
            existing = (
                db.query(StripeEvent)
                .filter(StripeEvent.stripe_event_id == event_id)
                .first()
            )
            if existing is not None:
                return True
            raise
        except Exception:
            db.rollback()
            raise
