from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_tenant
from app.db.dependencies import get_db
from app.models import Tenant
from app.schemas.usage import MonthlyUsageResponse
from app.services.usage_service import UsageService

router = APIRouter(tags=["Usage Reporting"])


@router.get(
    "/usage",
    response_model=MonthlyUsageResponse,
)
def get_usage(
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    return UsageService.get_monthly_usage(
        db=db,
        tenant_id=current_tenant.id,
    )
