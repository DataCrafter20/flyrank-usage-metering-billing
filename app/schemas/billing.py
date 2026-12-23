from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CheckoutResponse(BaseModel):
    session_id: str
    checkout_url: str


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan: str
    status: str
    monthly_api_limit: int
    monthly_token_limit: int
    price_cents: int
    currency: str
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
