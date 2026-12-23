import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_usage_tenant_idempotency",
        ),
        CheckConstraint(
            "usage_type IN ('api_call', 'ai_tokens')",
            name="ck_usage_type",
        ),
        CheckConstraint("quantity > 0", name="ck_usage_quantity"),
        CheckConstraint("input_tokens >= 0", name="ck_usage_input_tokens"),
        CheckConstraint(
            "cached_input_tokens >= 0 AND cached_input_tokens <= input_tokens",
            name="ck_usage_cached_tokens",
        ),
        CheckConstraint("output_tokens >= 0", name="ck_usage_output_tokens"),
        CheckConstraint(
            "reasoning_tokens >= 0 AND reasoning_tokens <= output_tokens",
            name="ck_usage_reasoning_tokens",
        ),
        CheckConstraint("cost_microusd >= 0", name="ck_usage_cost"),
        CheckConstraint(
            "api_cost_microusd >= 0",
            name="ck_usage_api_cost",
        ),
        CheckConstraint(
            "ai_token_cost_microusd >= 0",
            name="ck_usage_ai_token_cost",
        ),
        Index("ix_usage_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    usage_type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    input_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    cached_input_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    output_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    reasoning_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    cost_microusd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    api_cost_microusd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    ai_token_cost_microusd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    response_payload: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
