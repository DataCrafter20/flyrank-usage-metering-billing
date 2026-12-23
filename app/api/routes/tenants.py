from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_tenant
from app.models import Tenant

router = APIRouter(
    prefix="/tenants",
    tags=["Tenants"],
)


@router.get("/me")
def get_my_tenant(
    current_tenant: Tenant = Depends(get_current_tenant),
):
    return {
        "id": str(current_tenant.id),
        "name": current_tenant.name,
        "is_active": current_tenant.is_active,
    }
