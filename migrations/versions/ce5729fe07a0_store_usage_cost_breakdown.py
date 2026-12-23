"""store usage cost breakdown

Revision ID: ce5729fe07a0
Revises: ac7554f5ffe8
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ce5729fe07a0"
down_revision: str | Sequence[str] | None = "ac7554f5ffe8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usage_events",
        sa.Column(
            "api_cost_microusd",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "usage_events",
        sa.Column(
            "ai_token_cost_microusd",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
        ),
    )

    # Split historical costs using the project's API-call charge.
    op.execute(
        sa.text(
            """
            UPDATE usage_events
            SET
                api_cost_microusd = CASE
                    WHEN usage_type = 'api_call'
                    THEN LEAST(cost_microusd, quantity * 1000)
                    ELSE 0
                END,
                ai_token_cost_microusd = cost_microusd - CASE
                    WHEN usage_type = 'api_call'
                    THEN LEAST(cost_microusd, quantity * 1000)
                    ELSE 0
                END
            """
        )
    )

    op.create_check_constraint(
        "ck_usage_api_cost",
        "usage_events",
        "api_cost_microusd >= 0",
    )
    op.create_check_constraint(
        "ck_usage_ai_token_cost",
        "usage_events",
        "ai_token_cost_microusd >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_usage_ai_token_cost",
        "usage_events",
        type_="check",
    )
    op.drop_constraint(
        "ck_usage_api_cost",
        "usage_events",
        type_="check",
    )
    op.drop_column("usage_events", "ai_token_cost_microusd")
    op.drop_column("usage_events", "api_cost_microusd")
