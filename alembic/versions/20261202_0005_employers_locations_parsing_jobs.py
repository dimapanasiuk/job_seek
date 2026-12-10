"""Add employers, locations, parsing_jobs; lifecycle cols on jobs.

Revision ID: 20261202_0005
Revises: 20261202_0004
Create Date: 2026-12-02 18:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261202_0005"
down_revision: str | None = "20261202_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "employers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("name_normalized", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name_normalized", name="uq_employers_name_normalized"),
    )

    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("country", sa.Text(), nullable=False, server_default=""),
        sa.Column("region", sa.Text(), nullable=False, server_default=""),
        sa.Column("city", sa.Text(), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "country",
            "region",
            "city",
            name="uq_locations_country_region_city",
        ),
    )

    op.create_table(
        "parsing_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column(
            "cursor",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_fresh", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.add_column("jobs", sa.Column("employer_id", sa.Integer(), nullable=True))
    op.add_column("jobs", sa.Column("location_id", sa.Integer(), nullable=True))
    op.add_column(
        "jobs",
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "jobs",
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("jobs", sa.Column("raw_ref", sa.Text(), nullable=True))

    op.create_foreign_key(
        "fk_jobs_employer_id_employers",
        "jobs",
        "employers",
        ["employer_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_jobs_location_id_locations",
        "jobs",
        "locations",
        ["location_id"],
        ["id"],
    )
    op.create_index("ix_jobs_employer_id", "jobs", ["employer_id"])
    op.create_index("ix_jobs_location_id", "jobs", ["location_id"])

    # Backfill lifecycle from existing timestamps for already-synced rows.
    op.execute(
        """
        UPDATE jobs SET
            first_seen_at = COALESCE(fetched_at, updated_at),
            last_refreshed_at = COALESCE(fetched_at, updated_at)
        WHERE first_seen_at IS NULL OR last_refreshed_at IS NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_jobs_location_id", table_name="jobs")
    op.drop_index("ix_jobs_employer_id", table_name="jobs")
    op.drop_constraint("fk_jobs_location_id_locations", "jobs", type_="foreignkey")
    op.drop_constraint("fk_jobs_employer_id_employers", "jobs", type_="foreignkey")
    op.drop_column("jobs", "raw_ref")
    op.drop_column("jobs", "last_refreshed_at")
    op.drop_column("jobs", "first_seen_at")
    op.drop_column("jobs", "location_id")
    op.drop_column("jobs", "employer_id")
    op.drop_table("parsing_jobs")
    op.drop_table("locations")
    op.drop_table("employers")
