"""Make jobs.remote nullable.

Revision ID: 20261202_0003
Revises: 20261202_0002
Create Date: 2026-12-02 15:09:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261202_0003"
down_revision: str | None = "20261202_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "jobs",
        "remote",
        existing_type=sa.Boolean(),
        nullable=True,
        server_default=None,
    )


def downgrade() -> None:
    op.execute("UPDATE jobs SET remote = false WHERE remote IS NULL")
    op.alter_column(
        "jobs",
        "remote",
        existing_type=sa.Boolean(),
        nullable=False,
        server_default=sa.text("false"),
    )
