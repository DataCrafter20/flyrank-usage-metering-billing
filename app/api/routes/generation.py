from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_tenant
from app.db.dependencies import get_db
from app.models import Tenant
from app.schemas.generation import (
    GenerationRequest,
    GenerationResponse,
)
from app.services.metering_service import (
    IdempotencyConflictError,
    MeteringService,
)
from app.services.quota_service import (
    PaymentRequiredError,
    QuotaExceededError,
)

router = APIRouter(tags=["Usage Metering"])


@router.post(
    "/generate",
    response_model=GenerationResponse,
)
def generate(
    body: GenerationRequest,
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
        return MeteringService.generate(
            db=db,
            tenant_id=current_tenant.id,
            idempotency_key=idempotency_key,
            prompt=body.prompt,
        )

    except IdempotencyConflictError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from None

    except PaymentRequiredError as error:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(error),
        ) from None

    except QuotaExceededError as error:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": str(error),
                "current_usage": error.current_usage,
                "requested": error.requested,
                "limit": error.limit,
            },
        ) from None
