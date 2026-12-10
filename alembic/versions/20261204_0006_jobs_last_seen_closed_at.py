"""Add jobs.last_seen_at and jobs.closed_at.

Revision ID: 20261204_0006
Revises: 20261202_0005
Create Date: 2026-12-04 11:48:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0006"
down_revision: str | None = "20261202_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "jobs",
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE jobs
        SET last_seen_at = COALESCE(last_refreshed_at, first_seen_at, updated_at)
        WHERE last_seen_at IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column("jobs", "closed_at")
    op.drop_column("jobs", "last_seen_at")
