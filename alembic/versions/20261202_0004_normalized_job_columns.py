"""Reshape jobs table for NormalizedJob.

Revision ID: 20261202_0004
Revises: 20261202_0003
Create Date: 2026-12-02 15:14:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261202_0004"
down_revision: str | None = "20261202_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("external_id", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("job_url", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("apply_url", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("employer_name", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("employer_url", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("employer_logo", sa.Text(), nullable=True))
    op.add_column(
        "jobs",
        sa.Column(
            "location_struct", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
    )
    op.add_column(
        "jobs",
        sa.Column("remote_type", sa.Text(), nullable=False, server_default="unknown"),
    )
    op.add_column(
        "jobs",
        sa.Column(
            "remote_regions", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
    )
    op.add_column("jobs", sa.Column("category", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("grade", sa.Text(), nullable=True))
    op.add_column(
        "jobs",
        sa.Column(
            "employment_type", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
    )
    op.add_column(
        "jobs",
        sa.Column("industry", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("jobs", sa.Column("salary_min", sa.Float(), nullable=True))
    op.add_column("jobs", sa.Column("salary_max", sa.Float(), nullable=True))
    op.add_column("jobs", sa.Column("salary_currency", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("salary_period", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("description_full", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("description_short", sa.Text(), nullable=True))
    op.add_column(
        "jobs",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "jobs",
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "jobs",
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "jobs",
        sa.Column(
            "warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    op.execute(
        """
        UPDATE jobs SET
            external_id = CASE
                WHEN position(':' in id) > 0 THEN substring(id from position(':' in id) + 1)
                ELSE id
            END,
            job_url = NULLIF(url, ''),
            employer_name = NULLIF(company_name, ''),
            location_struct = CASE
                WHEN location IS NULL OR location = '' THEN NULL
                ELSE jsonb_build_object('city', location)
            END,
            remote_type = CASE
                WHEN remote IS TRUE THEN 'remote'
                WHEN remote IS FALSE THEN 'onsite'
                ELSE 'unknown'
            END,
            employment_type = CASE
                WHEN job_types IS NULL OR job_types = '[]'::jsonb THEN NULL
                ELSE job_types
            END,
            description_full = NULLIF(description, ''),
            published_at = created_at,
            extra = COALESCE(other, '{}'::jsonb)
        """
    )

    op.execute(
        """
        DELETE FROM jobs a
        USING jobs b
        WHERE a.source = b.source
          AND a.external_id = b.external_id
          AND a.ctid < b.ctid
        """
    )

    op.alter_column("jobs", "external_id", nullable=False)
    op.alter_column("jobs", "tags", existing_type=postgresql.JSONB(), nullable=True)

    op.drop_column("jobs", "company_name")
    op.drop_column("jobs", "location")
    op.drop_column("jobs", "remote")
    op.drop_column("jobs", "url")
    op.drop_column("jobs", "description")
    op.drop_column("jobs", "job_types")
    op.drop_column("jobs", "other")
    op.drop_column("jobs", "created_at")

    op.alter_column("jobs", "location_struct", new_column_name="location")

    op.create_unique_constraint(
        "uq_jobs_source_external_id",
        "jobs",
        ["source", "external_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_jobs_source_external_id", "jobs", type_="unique")
    op.alter_column("jobs", "location", new_column_name="location_struct")

    op.add_column(
        "jobs",
        sa.Column("company_name", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "jobs",
        sa.Column("location", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "jobs",
        sa.Column("remote", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "jobs",
        sa.Column("url", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "jobs",
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "jobs",
        sa.Column(
            "job_types",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "jobs",
        sa.Column(
            "other",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "jobs",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.execute(
        """
        UPDATE jobs SET
            company_name = COALESCE(employer_name, ''),
            location = COALESCE(location_struct->>'city', location_struct->>'region', ''),
            remote = CASE remote_type
                WHEN 'remote' THEN TRUE
                WHEN 'onsite' THEN FALSE
                ELSE NULL
            END,
            url = COALESCE(job_url, ''),
            description = COALESCE(description_full, ''),
            job_types = COALESCE(employment_type, '[]'::jsonb),
            other = COALESCE(extra, '{}'::jsonb),
            created_at = published_at
        """
    )

    op.drop_column("jobs", "warnings")
    op.drop_column("jobs", "extra")
    op.drop_column("jobs", "source_updated_at")
    op.drop_column("jobs", "published_at")
    op.drop_column("jobs", "description_short")
    op.drop_column("jobs", "description_full")
    op.drop_column("jobs", "salary_period")
    op.drop_column("jobs", "salary_currency")
    op.drop_column("jobs", "salary_max")
    op.drop_column("jobs", "salary_min")
    op.drop_column("jobs", "industry")
    op.drop_column("jobs", "employment_type")
    op.drop_column("jobs", "grade")
    op.drop_column("jobs", "category")
    op.drop_column("jobs", "remote_regions")
    op.drop_column("jobs", "remote_type")
    op.drop_column("jobs", "location_struct")
    op.drop_column("jobs", "employer_logo")
    op.drop_column("jobs", "employer_url")
    op.drop_column("jobs", "employer_name")
    op.drop_column("jobs", "apply_url")
    op.drop_column("jobs", "job_url")
    op.drop_column("jobs", "external_id")
