import json

import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.dependencies import get_db
from app.services.stripe_webhook_service import (
    SUPPORTED_STRIPE_EVENTS,
    StripeWebhookService,
)

router = APIRouter(prefix="/webhooks", tags=["Stripe Webhooks"])


@router.post("/stripe")
async def receive_stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    if not settings.stripe_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe webhook signing secret is not configured.",
        )

    if not stripe_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Stripe-Signature header.",
        )

    payload = await request.body()

    try:
        stripe.Webhook.construct_event(
            payload=payload,
            sig_header=stripe_signature,
            secret=settings.stripe_webhook_secret,
        )
    except (ValueError, stripe.SignatureVerificationError) as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Stripe webhook signature or payload.",
        ) from error

    # Use the verified original JSON payload as a regular Python dictionary.
    event_data = json.loads(payload)

    if event_data.get("type") not in SUPPORTED_STRIPE_EVENTS:
        return {"received": True, "ignored": True}

    try:
        duplicate = StripeWebhookService.record_event(db, event_data)
    except Exception as error:
        # A non-2xx response asks Stripe to retry delivery.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to persist Stripe webhook event.",
        ) from error

    return {"received": True, "duplicate": duplicate}
