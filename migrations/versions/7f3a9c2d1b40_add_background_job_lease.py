"""Add background job recovery leases."""

import sqlalchemy as sa
from alembic import op

revision = "7f3a9c2d1b40"
down_revision = "ce5729fe07a0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "background_jobs",
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("background_jobs", "locked_at")
