from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Plan
from app.repositories.usage_repository import UsageRepository


class QuotaExceededError(Exception):
    def __init__(
        self,
        message: str,
        current_usage: int,
        requested: int,
        limit: int,
    ):
        super().__init__(message)
        self.current_usage = current_usage
        self.requested = requested
        self.limit = limit


class QuotaService:

    @staticmethod
    def get_month_period() -> tuple[datetime, datetime]:
        now = datetime.now(UTC)

        period_start = now.replace(
            day=1,
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )

        if period_start.month == 12:
            period_end = period_start.replace(
                year=period_start.year + 1,
                month=1,
            )
        else:
            period_end = period_start.replace(
                month=period_start.month + 1,
            )

        return period_start, period_end

    @staticmethod
    def get_tenant_plan(db: Session, tenant_id: UUID) -> Plan:
        plan = UsageRepository.get_current_plan(db, tenant_id)

        if plan is None:
            plan = UsageRepository.get_free_plan(db)

        if plan is None:
            raise RuntimeError(
                "The Free plan is missing or inactive. Seed the plans first."
            )

        return plan

    @staticmethod
    def check_generation_quota(
        db: Session,
        tenant_id: UUID,
        requested_tokens: int,
    ) -> Plan:
        plan = QuotaService.get_tenant_plan(db, tenant_id)
        period_start, period_end = QuotaService.get_month_period()

        current_calls = UsageRepository.get_monthly_api_calls(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        current_tokens = UsageRepository.get_monthly_tokens(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        if current_calls + 1 > plan.monthly_api_limit:
            raise QuotaExceededError(
                "Monthly API call quota exceeded.",
                current_calls,
                1,
                plan.monthly_api_limit,
            )

        if current_tokens + requested_tokens > plan.monthly_token_limit:
            raise QuotaExceededError(
                "Monthly AI token quota exceeded.",
                current_tokens,
                requested_tokens,
                plan.monthly_token_limit,
            )

        return plan
