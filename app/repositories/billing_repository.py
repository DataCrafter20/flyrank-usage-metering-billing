from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Plan, Subscription


class BillingRepository:

    @staticmethod
    def get_plan_by_name(db: Session, name: str) -> Plan | None:
        statement = select(Plan).where(
            Plan.name == name,
            Plan.is_active.is_(True),
        )
        return db.scalar(statement)

    @staticmethod
    def get_current_subscription(
        db: Session,
        tenant_id: UUID,
    ) -> Subscription | None:
        statement = (
            select(Subscription)
            .where(
                Subscription.tenant_id == tenant_id,
                Subscription.status.in_(["active", "trialing"]),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        return db.scalar(statement)

    @staticmethod
    def get_plan_by_id(db: Session, plan_id: UUID) -> Plan | None:
        return db.get(Plan, plan_id)
