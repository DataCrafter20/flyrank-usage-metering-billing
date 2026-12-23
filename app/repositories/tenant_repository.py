from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Tenant


class TenantRepository:

    @staticmethod
    def create(db: Session, name: str, api_key_hash: str) -> Tenant:
        tenant = Tenant(
            name=name,
            api_key_hash=api_key_hash,
        )
        db.add(tenant)
        db.flush()
        return tenant

    @staticmethod
    def get_by_api_key_hash(db: Session, api_key_hash: str):
        statement = select(Tenant).where(
            Tenant.api_key_hash == api_key_hash
        )
        return db.scalar(statement)
