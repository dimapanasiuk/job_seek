"""Canonical normalized job contract (homework step 1)."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, computed_field


class RemoteType(StrEnum):
    ONSITE = "onsite"
    HYBRID = "hybrid"
    REMOTE = "remote"
    UNKNOWN = "unknown"


class Grade(StrEnum):
    INTERN = "intern"
    JUNIOR = "junior"
    MIDDLE = "middle"
    SENIOR = "senior"
    LEAD = "lead"
    STAFF = "staff"
    PRINCIPAL = "principal"
    DIRECTOR = "director"
    EXECUTIVE = "executive"
    OTHER = "other"


class JobCategory(StrEnum):
    """Canonical job categories used in FetchRequest and NormalizedJob.category."""

    DEV = "dev"
    ENGINEERING = "engineering"
    DATA = "data"
    DESIGN = "design"
    PRODUCT = "product"
    MARKETING = "marketing"
    SALES = "sales"
    SUPPORT = "support"
    HR = "hr"
    FINANCE = "finance"
    OTHER = "other"


class JobLocation(BaseModel):
    """Flat country/region/city; groups like EU can live in region for now."""

    country: str | None = None
    region: str | None = None
    city: str | None = None


class NormalizedJob(BaseModel):
    """Provider-agnostic job after normalize(). Only source/external_id/title required."""

    source: str
    external_id: str
    title: str

    job_url: str | None = None
    apply_url: str | None = None

    employer_name: str | None = None
    employer_url: str | None = None
    employer_logo: str | None = None

    location: JobLocation | None = None
    remote_type: RemoteType = RemoteType.UNKNOWN
    remote_regions: list[str] | None = None

    category: str | None = None
    grade: Grade | None = None
    employment_type: list[str] | None = None
    industry: list[str] | None = None
    tags: list[str] | None = None

    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None

    description_full: str | None = None
    description_short: str | None = None

    published_at: datetime | None = None
    source_updated_at: datetime | None = None
    fetched_at: datetime | None = None

    extra: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def id(self) -> str:
        return f"{self.source}:{self.external_id}"
