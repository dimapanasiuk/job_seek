"""Job ORM model."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Job(Base):
    """Persisted normalized job vacancy."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_jobs_source_external_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    source: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)

    job_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    apply_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    employer_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("employers.id"),
        nullable=True,
        index=True,
    )
    employer_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    employer_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    employer_logo: Mapped[str | None] = mapped_column(Text, nullable=True)

    location_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("locations.id"),
        nullable=True,
        index=True,
    )
    location: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    remote_type: Mapped[str] = mapped_column(Text, nullable=False, default="unknown")
    remote_regions: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)

    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    grade: Mapped[str | None] = mapped_column(Text, nullable=True)
    employment_type: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)
    industry: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)
    tags: Mapped[list[Any] | None] = mapped_column(JSONB, nullable=True)

    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    salary_period: Mapped[str | None] = mapped_column(Text, nullable=True)

    description_full: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_short: Mapped[str | None] = mapped_column(Text, nullable=True)

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    fetched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    first_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_refreshed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    raw_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    warnings: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the row to NormalizedJob-compatible shape."""
        return {
            "id": self.id,
            "source": self.source,
            "external_id": self.external_id,
            "title": self.title,
            "job_url": self.job_url,
            "apply_url": self.apply_url,
            "employer_name": self.employer_name,
            "employer_url": self.employer_url,
            "employer_logo": self.employer_logo,
            "location": self.location,
            "remote_type": self.remote_type,
            "remote_regions": list(self.remote_regions)
            if self.remote_regions is not None
            else None,
            "category": self.category,
            "grade": self.grade,
            "employment_type": list(self.employment_type)
            if self.employment_type is not None
            else None,
            "industry": list(self.industry) if self.industry is not None else None,
            "tags": list(self.tags) if self.tags is not None else None,
            "salary_min": self.salary_min,
            "salary_max": self.salary_max,
            "salary_currency": self.salary_currency,
            "salary_period": self.salary_period,
            "description_full": self.description_full,
            "description_short": self.description_short,
            "published_at": self.published_at,
            "source_updated_at": self.source_updated_at,
            "fetched_at": self.fetched_at,
            "extra": dict(self.extra) if self.extra else {},
            "warnings": list(self.warnings) if self.warnings else [],
        }
