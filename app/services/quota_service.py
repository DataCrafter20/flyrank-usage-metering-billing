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


class PaymentRequiredError(Exception):
    pass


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
        subscription = UsageRepository.get_latest_subscription(db, tenant_id)

        if subscription is not None:
            subscription_plan = db.get(Plan, subscription.plan_id)

            if (
                subscription_plan is not None
                and subscription_plan.name == "Pro"
                and subscription.status in {"past_due", "unpaid", "canceled"}
            ):
                raise PaymentRequiredError(
                    f"Your Pro subscription is {subscription.status}. "
                    "Update your payment details or choose a plan to continue."
                )

            if (
                subscription_plan is not None
                and subscription_plan.is_active
                and subscription.status in {"active", "trialing"}
            ):
                return subscription_plan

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
