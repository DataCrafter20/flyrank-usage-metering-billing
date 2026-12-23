from sqlalchemy.orm import Session

from app.core.security import generate_api_key, hash_api_key
from app.models import Tenant
from app.repositories.tenant_repository import TenantRepository


class TenantService:

    @staticmethod
    def create_tenant(db: Session, name: str) -> tuple[Tenant, str]:
        cleaned_name = name.strip()

        if not cleaned_name:
            raise ValueError("Tenant name cannot be empty.")

        if len(cleaned_name) > 150:
            raise ValueError("Tenant name cannot exceed 150 characters.")

        api_key = generate_api_key()
        api_key_hash = hash_api_key(api_key)

        try:
            tenant = TenantRepository.create(
                db=db,
                name=cleaned_name,
                api_key_hash=api_key_hash,
            )
            db.commit()
            db.refresh(tenant)

            return tenant, api_key

        except Exception:
            db.rollback()
            raise
