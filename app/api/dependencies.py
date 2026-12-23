from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import hash_api_key
from app.db.dependencies import get_db
from app.models import Tenant
from app.repositories.tenant_repository import TenantRepository

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_tenant(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Tenant:

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    api_key_hash = hash_api_key(credentials.credentials)

    tenant = TenantRepository.get_by_api_key_hash(
        db=db,
        api_key_hash=api_key_hash,
    )

    if tenant is None or not tenant.is_active:
        raise unauthorized

    return tenant
