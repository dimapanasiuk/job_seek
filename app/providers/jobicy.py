"""Jobicy remote jobs API client."""

from datetime import UTC, datetime
from typing import Any, cast

from app.clients import AsyncHttpClient
from app.normalize import normalize_employer_name, normalize_grade
from app.providers.source import JobSource
from app.schemas.normalized_job import JobLocation, NormalizedJob, RemoteType

SOURCE = JobSource.JOBICY


def _as_str_list(value: object) -> list[str] | None:
    if isinstance(value, str):
        return [value] if value else None
    if not isinstance(value, list):
        return None
    items = [str(item) for item in cast("list[object]", value) if item is not None]
    return items or None


def _parse_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _as_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _external_id(raw: dict[str, Any]) -> str | None:
    raw_id = raw.get("id")
    if raw_id is not None and str(raw_id).strip():
        return str(raw_id).strip()
    slug = raw.get("jobSlug") or raw.get("url")
    if slug is not None and str(slug).strip():
        return str(slug).strip()
    return None


def _normalize_job(
    raw: dict[str, Any], *, fetched_at: datetime
) -> NormalizedJob | None:
    """Map a Jobicy payload item to NormalizedJob."""
    external_id = _external_id(raw)
    title = raw.get("jobTitle")
    if external_id is None or title is None or not str(title).strip():
        return None

    warnings: list[str] = [
        "jobicy has no remote field; remote_type=unknown",
    ]

    grade, grade_warning = normalize_grade(raw.get("jobLevel"))
    if grade_warning:
        warnings.append(grade_warning)

    geo = raw.get("jobGeo")
    remote_regions: list[str] | None = None
    location: JobLocation | None = None
    if geo is not None and str(geo).strip():
        geo_text = str(geo).strip()
        remote_regions = [geo_text]
        location = JobLocation(region=geo_text)
        warnings.append(
            "jobicy jobGeo stored as remote_regions/region; not ISO location"
        )

    description_full_raw = raw.get("jobDescription")
    description_short_raw = raw.get("jobExcerpt")
    description_full = (
        str(description_full_raw) if description_full_raw is not None else None
    )
    description_short = (
        str(description_short_raw) if description_short_raw is not None else None
    )
    if description_full is None and description_short is not None:
        warnings.append("description_full missing; only excerpt available")

    job_url = str(raw["url"]).strip() if raw.get("url") else None
    logo = raw.get("companyLogo")
    employer_url = None
    company_slug = raw.get("companySlug")
    if company_slug:
        employer_url = f"https://jobicy.com/company/{company_slug}"

    extra: dict[str, Any] = {}
    expiry = raw.get("expiryDate")
    if expiry is not None and expiry != "":
        extra["expiry_date"] = expiry

    return NormalizedJob(
        source=SOURCE,
        external_id=external_id,
        title=str(title).strip(),
        job_url=job_url,
        employer_name=normalize_employer_name(raw.get("companyName")),
        employer_url=employer_url,
        employer_logo=str(logo) if logo else None,
        location=location,
        remote_type=RemoteType.UNKNOWN,
        remote_regions=remote_regions,
        grade=grade,
        employment_type=_as_str_list(raw.get("jobType")),
        industry=_as_str_list(raw.get("jobIndustry")),
        tags=None,
        salary_min=_as_float(raw.get("salaryMin")),
        salary_max=_as_float(raw.get("salaryMax")),
        salary_currency=str(raw["salaryCurrency"])
        if raw.get("salaryCurrency") not in (None, "")
        else None,
        salary_period=str(raw["salaryPeriod"])
        if raw.get("salaryPeriod") not in (None, "")
        else None,
        description_full=description_full,
        description_short=description_short,
        published_at=_parse_datetime(raw.get("pubDate")),
        fetched_at=fetched_at,
        extra=extra,
        warnings=warnings,
    )


def _dict_list(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [
        cast("dict[str, Any]", item)
        for item in cast("list[object]", value)
        if isinstance(item, dict)
    ]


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

        page_jobs = _dict_list(payload.get("jobs"))
        if not page_jobs:
            break

        for item in page_jobs:
            normalized = _normalize_job(item, fetched_at=fetched_at)
            if normalized is not None:
                jobs.append(normalized)

        next_cursor = payload.get("nextCursor")
        has_more = bool(payload.get("hasMore"))
        if not has_more or not isinstance(next_cursor, str) or not next_cursor:
            break
        cursor = next_cursor

    return jobs
