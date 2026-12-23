from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_tenant
from app.db.dependencies import get_db
from app.models import Tenant
from app.schemas.billing import CheckoutResponse, SubscriptionResponse
from app.services.billing_service import (
    ActiveSubscriptionError,
    BillingConfigurationError,
    BillingService,
    CheckoutProviderError,
)

router = APIRouter(prefix="/billing", tags=["Billing"])


@router.post(
    "/checkout",
    response_model=CheckoutResponse,
    status_code=status.HTTP_200_OK,
)
def create_checkout(
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
    ),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    try:
        return BillingService.create_checkout_session(
            db=db,
            tenant_id=current_tenant.id,
            idempotency_key=idempotency_key,
        )
    except ActiveSubscriptionError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from None
    except BillingConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from None
    except CheckoutProviderError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from None


@router.get(
    "/subscription",
    response_model=SubscriptionResponse,
)
def get_subscription(
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    try:
        return BillingService.get_subscription(
            db=db,
            tenant_id=current_tenant.id,
        )
    except BillingConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from None
