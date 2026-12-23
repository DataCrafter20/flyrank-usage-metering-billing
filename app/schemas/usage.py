from datetime import datetime

from pydantic import BaseModel


class MonthlyUsageResponse(BaseModel):
    period_start: datetime
    period_end: datetime
    plan: str

    api_calls_used: int
    api_calls_limit: int

    ai_tokens_used: int
    ai_tokens_limit: int

    api_usage_cost_microusd: int
    ai_token_cost_microusd: int
    total_cost_microusd: int

    currency: str
