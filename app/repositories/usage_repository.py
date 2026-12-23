from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Plan, Subscription, Tenant, UsageEvent


class UsageRepository:

    @staticmethod
    def lock_tenant(db: Session, tenant_id: UUID) -> Tenant | None:
        statement = (
            select(Tenant)
            .where(Tenant.id == tenant_id)
            .with_for_update()
        )
        return db.scalar(statement)

    @staticmethod
    def get_by_idempotency_key(
        db: Session,
        tenant_id: UUID,
        idempotency_key: str,
    ) -> UsageEvent | None:
        statement = select(UsageEvent).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.idempotency_key == idempotency_key,
        )
        return db.scalar(statement)

    @staticmethod
    def get_current_plan(db: Session, tenant_id: UUID) -> Plan | None:
        statement = (
            select(Plan)
            .join(Subscription, Subscription.plan_id == Plan.id)
            .where(
                Subscription.tenant_id == tenant_id,
                Subscription.status.in_(["active", "trialing"]),
                Plan.is_active.is_(True),
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        return db.scalar(statement)

    @staticmethod
    def get_latest_subscription(
        db: Session,
        tenant_id: UUID,
    ) -> Subscription | None:
        statement = (
            select(Subscription)
            .where(Subscription.tenant_id == tenant_id)
            .order_by(Subscription.created_at.desc(), Subscription.id.desc())
            .limit(1)
        )
        return db.scalar(statement)

    @staticmethod
    def get_free_plan(db: Session) -> Plan | None:
        statement = select(Plan).where(
            Plan.name == "Free",
            Plan.is_active.is_(True),
        )
        return db.scalar(statement)

    @staticmethod
    def get_monthly_api_calls(
        db: Session,
        tenant_id: UUID,
        period_start: datetime,
        period_end: datetime,
    ) -> int:
        statement = select(
            func.coalesce(func.sum(UsageEvent.quantity), 0)
        ).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.usage_type == "api_call",
            UsageEvent.created_at >= period_start,
            UsageEvent.created_at < period_end,
        )
        return int(db.scalar(statement) or 0)

    @staticmethod
    def get_monthly_tokens(
        db: Session,
        tenant_id: UUID,
        period_start: datetime,
        period_end: datetime,
    ) -> int:
        statement = select(
            func.coalesce(
                func.sum(
                    UsageEvent.input_tokens + UsageEvent.output_tokens
                ),
                0,
            )
        ).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.usage_type == "api_call",
            UsageEvent.created_at >= period_start,
            UsageEvent.created_at < period_end,
        )
        return int(db.scalar(statement) or 0)

    @staticmethod
    def get_monthly_api_cost_microusd(
        db: Session,
        tenant_id: UUID,
        period_start: datetime,
        period_end: datetime,
    ) -> int:
        statement = select(
            func.coalesce(func.sum(UsageEvent.api_cost_microusd), 0)
        ).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.usage_type == "api_call",
            UsageEvent.created_at >= period_start,
            UsageEvent.created_at < period_end,
        )
        return int(db.scalar(statement) or 0)

    @staticmethod
    def get_monthly_ai_token_cost_microusd(
        db: Session,
        tenant_id: UUID,
        period_start: datetime,
        period_end: datetime,
    ) -> int:
        statement = select(
            func.coalesce(
                func.sum(UsageEvent.ai_token_cost_microusd), 0
            )
        ).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.usage_type == "api_call",
            UsageEvent.created_at >= period_start,
            UsageEvent.created_at < period_end,
        )
        return int(db.scalar(statement) or 0)

    @staticmethod
    def get_monthly_cost_microusd(
        db: Session,
        tenant_id: UUID,
        period_start: datetime,
        period_end: datetime,
    ) -> int:
        statement = select(
            func.coalesce(func.sum(UsageEvent.cost_microusd), 0)
        ).where(
            UsageEvent.tenant_id == tenant_id,
            UsageEvent.usage_type == "api_call",
            UsageEvent.created_at >= period_start,
            UsageEvent.created_at < period_end,
        )
        return int(db.scalar(statement) or 0)

    @staticmethod
    def create(db: Session, event: UsageEvent) -> UsageEvent:
        db.add(event)
        db.flush()
        return event
