from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.usage_repository import UsageRepository
from app.services.quota_service import QuotaService


class UsageService:

    @staticmethod
    def get_monthly_usage(
        db: Session,
        tenant_id: UUID,
    ) -> dict:
        period_start, period_end = QuotaService.get_month_period()

        plan = QuotaService.get_tenant_plan(db, tenant_id)

        api_calls = UsageRepository.get_monthly_api_calls(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        ai_tokens = UsageRepository.get_monthly_tokens(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        api_cost = UsageRepository.get_monthly_api_cost_microusd(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        token_cost = UsageRepository.get_monthly_ai_token_cost_microusd(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        total_cost = UsageRepository.get_monthly_cost_microusd(
            db,
            tenant_id,
            period_start,
            period_end,
        )

        return {
            "period_start": period_start,
            "period_end": period_end,
            "plan": plan.name,
            "api_calls_used": api_calls,
            "api_calls_limit": plan.monthly_api_limit,
            "ai_tokens_used": ai_tokens,
            "ai_tokens_limit": plan.monthly_token_limit,
            "api_usage_cost_microusd": api_cost,
            "ai_token_cost_microusd": token_cost,
            "total_cost_microusd": total_cost,
            "currency": plan.currency,
        }
