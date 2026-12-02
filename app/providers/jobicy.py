"""Jobicy remote jobs API client."""

from datetime import UTC, datetime
from typing import Any

from app.clients import AsyncHttpClient
from app.normalize import normalize_employer_name, normalize_grade
from app.providers.source import JobSource
from app.providers.util import (
    as_float,
    as_str_list,
    dict_list,
    jobs_from_page,
    optional_str,
    parse_iso_datetime,
)
from app.schemas.normalized_job import JobLocation, NormalizedJob, RemoteType

SOURCE = JobSource.JOBICY


def _external_id(raw: dict[str, Any]) -> str | None:
    return (
        optional_str(raw.get("id"))
        or optional_str(raw.get("jobSlug"))
        or optional_str(raw.get("url"))
    )


def _normalize_job(
    raw: dict[str, Any], *, fetched_at: datetime
) -> NormalizedJob | None:
    """Map a Jobicy payload item to NormalizedJob."""
    external_id = _external_id(raw)
    title = optional_str(raw.get("jobTitle"))
    if external_id is None or title is None:
        return None

    warnings: list[str] = [
        "jobicy has no remote field; remote_type=unknown",
    ]

    grade, grade_warning = normalize_grade(raw.get("jobLevel"))
    if grade_warning:
        warnings.append(grade_warning)

    remote_regions: list[str] | None = None
    location: JobLocation | None = None
    geo_text = optional_str(raw.get("jobGeo"))
    if geo_text is not None:
        remote_regions = [geo_text]
        location = JobLocation(region=geo_text)
        warnings.append(
            "jobicy jobGeo stored as remote_regions/region; not ISO location"
        )

    description_full = (
        str(raw["jobDescription"]) if raw.get("jobDescription") is not None else None
    )
    description_short = (
        str(raw["jobExcerpt"]) if raw.get("jobExcerpt") is not None else None
    )
    if description_full is None and description_short is not None:
        warnings.append("description_full missing; only excerpt available")

    company_slug = optional_str(raw.get("companySlug"))
    employer_url = (
        f"https://jobicy.com/company/{company_slug}" if company_slug else None
    )

    extra: dict[str, Any] = {}
    expiry = raw.get("expiryDate")
    if expiry not in (None, ""):
        extra["expiry_date"] = expiry

    return NormalizedJob(
        source=SOURCE,
        external_id=external_id,
        title=title,
        job_url=optional_str(raw.get("url")),
        employer_name=normalize_employer_name(raw.get("companyName"))[0],
        employer_url=employer_url,
        employer_logo=optional_str(raw.get("companyLogo")),
        location=location,
        remote_type=RemoteType.UNKNOWN,
        remote_regions=remote_regions,
        grade=grade,
        employment_type=as_str_list(raw.get("jobType")),
        industry=as_str_list(raw.get("jobIndustry")),
        tags=None,
        salary_min=as_float(raw.get("salaryMin")),
        salary_max=as_float(raw.get("salaryMax")),
        salary_currency=optional_str(raw.get("salaryCurrency")),
        salary_period=optional_str(raw.get("salaryPeriod")),
        description_full=description_full,
        description_short=description_short,
        published_at=parse_iso_datetime(raw.get("pubDate")),
        fetched_at=fetched_at,
        extra=extra,
        warnings=warnings,
    )


async def _fetch_page(
    client: AsyncHttpClient,
    *,
    base_url: str,
    count: int,
    cursor: str | None,
) -> dict[str, Any]:
    params: dict[str, str | int] = {"count": count}
    if cursor:
        params["cursor"] = cursor
    return await client.get_json(base_url, params=params)


async def fetch_jobs(
    *,
    client: AsyncHttpClient,
    base_url: str,
    max_pages: int,
    count: int = 200,
) -> list[NormalizedJob]:
    """Fetch and normalize jobs from Jobicy across up to ``max_pages``."""
    if max_pages < 1:
        return []

    fetched_at = datetime.now(tz=UTC)
    jobs: list[NormalizedJob] = []
    cursor: str | None = None

    for _ in range(max_pages):
        payload = await _fetch_page(
            client,
            base_url=base_url,
            count=count,
            cursor=cursor,
        )
        page_jobs = dict_list(payload.get("jobs"))
        if not page_jobs:
            break

        jobs.extend(
            jobs_from_page(
                page_jobs,
                normalize=lambda item: _normalize_job(item, fetched_at=fetched_at),
            )
        )

        next_cursor = payload.get("nextCursor")
        has_more = bool(payload.get("hasMore"))
        if not has_more or not isinstance(next_cursor, str) or not next_cursor:
            break
        cursor = next_cursor

    return jobs
