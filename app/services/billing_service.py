import hashlib
import logging
from uuid import UUID

import stripe
from sqlalchemy.orm import Session

from app.core.config import settings
from app.repositories.billing_repository import BillingRepository

logger = logging.getLogger(__name__)


class BillingConfigurationError(Exception):
    pass


class ActiveSubscriptionError(Exception):
    pass


class CheckoutProviderError(Exception):
    pass


class BillingService:

    @staticmethod
    def create_checkout_session(
        db: Session,
        tenant_id: UUID,
        idempotency_key: str,
    ) -> dict:
        if not settings.stripe_secret_key:
            raise BillingConfigurationError(
                "Stripe is not configured. Set STRIPE_SECRET_KEY."
            )

        existing_subscription = BillingRepository.get_current_subscription(
            db,
            tenant_id,
        )

        if existing_subscription is not None:
            raise ActiveSubscriptionError(
                "This tenant already has an active subscription."
            )

        pro_plan = BillingRepository.get_plan_by_name(db, "Pro")

        if pro_plan is None:
            raise BillingConfigurationError(
                "The active Pro plan is missing. Seed the plans first."
            )

        if not pro_plan.stripe_price_id:
            raise BillingConfigurationError(
                "The Pro plan has no Stripe Price ID configured."
            )

        metadata = {
            "tenant_id": str(tenant_id),
            "plan_id": str(pro_plan.id),
        }

        # Stripe idempotency keys are deterministic for a tenant and request.
        # Hashing keeps the key a predictable length and avoids storing secrets.
        key_hash = hashlib.sha256(
            idempotency_key.encode("utf-8")
        ).hexdigest()

        stripe_idempotency_key = (
            f"flyrank-checkout-{tenant_id}-{key_hash}"
        )

        params = {
            "mode": "subscription",
            "line_items": [
                {
                    "price": pro_plan.stripe_price_id,
                    "quantity": 1,
                }
            ],
            "success_url": settings.stripe_success_url,
            "cancel_url": settings.stripe_cancel_url,
            "client_reference_id": str(tenant_id),
            "metadata": metadata,
            "subscription_data": {
                "metadata": metadata,
            },
        }

        try:
            client = stripe.StripeClient(settings.stripe_secret_key)

            session = client.v1.checkout.sessions.create(
                params,
                options={
                    "idempotency_key": stripe_idempotency_key,
                },
            )
        except stripe.StripeError as error:
            logger.error(
                "Stripe Checkout failed: error_type=%s code=%s "
                "http_status=%s request_id=%s message=%s",
                type(error).__name__,
                error.code,
                error.http_status,
                error.request_id,
                error.user_message or str(error),
            )
            raise CheckoutProviderError(
                "Stripe could not create the Checkout session."
            ) from error

        if not session.url or not session.id:
            raise CheckoutProviderError(
                "Stripe returned an incomplete Checkout session."
            )

        return {
            "session_id": session.id,
            "checkout_url": session.url,
        }

    @staticmethod
    def get_subscription(
        db: Session,
        tenant_id: UUID,
    ) -> dict:
        subscription = BillingRepository.get_current_subscription(
            db,
            tenant_id,
        )

        if subscription is None:
            plan = BillingRepository.get_plan_by_name(db, "Free")

            if plan is None:
                raise BillingConfigurationError(
                    "The active Free plan is missing. Seed the plans first."
                )

            return {
                "plan": plan.name,
                "status": "free",
                "monthly_api_limit": plan.monthly_api_limit,
                "monthly_token_limit": plan.monthly_token_limit,
                "price_cents": plan.price_cents,
                "currency": plan.currency,
                "current_period_start": None,
                "current_period_end": None,
            }

        plan = BillingRepository.get_plan_by_id(
            db,
            subscription.plan_id,
        )

        if plan is None:
            raise BillingConfigurationError(
                "The subscription references a missing plan."
            )

        return {
            "plan": plan.name,
            "status": subscription.status,
            "monthly_api_limit": plan.monthly_api_limit,
            "monthly_token_limit": plan.monthly_token_limit,
            "price_cents": plan.price_cents,
            "currency": plan.currency,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
        }
