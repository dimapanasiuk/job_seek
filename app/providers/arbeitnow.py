"""Arbeitnow job board API client."""

from datetime import UTC, datetime
from typing import Any, cast

from app.clients import AsyncHttpClient
from app.normalize import normalize_employer_name, normalize_remote_type
from app.providers.source import JobSource
from app.schemas.normalized_job import JobLocation, NormalizedJob

SOURCE = JobSource.ARBEITNOW


def _as_str_list(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    items = [str(item) for item in cast("list[object]", value) if item is not None]
    return items or None


def _published_at(value: object) -> datetime | None:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=UTC)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
    return None


def _external_id(raw: dict[str, Any]) -> str | None:
    slug = raw.get("slug")
    if slug is not None and str(slug).strip():
        return str(slug).strip()
    url = raw.get("url")
    if url is not None and str(url).strip():
        return str(url).strip()
    return None


def _normalize_job(
    raw: dict[str, Any], *, fetched_at: datetime
) -> NormalizedJob | None:
    """Map an Arbeitnow payload item to NormalizedJob."""
    external_id = _external_id(raw)
    title = raw.get("title")
    if external_id is None or title is None or not str(title).strip():
        return None

    warnings: list[str] = []
    remote_type, remote_warning = normalize_remote_type(raw.get("remote"))
    if remote_warning:
        warnings.append(remote_warning)

    location_raw = raw.get("location")
    location: JobLocation | None = None
    if location_raw is not None and str(location_raw).strip():
        location = JobLocation(city=str(location_raw).strip())
        warnings.append("arbeitnow location has no ISO country; stored as city")

    job_url = str(raw["url"]).strip() if raw.get("url") else None
    description = raw.get("description")
    description_full = str(description) if description is not None else None

    return NormalizedJob(
        source=SOURCE,
        external_id=external_id,
        title=str(title).strip(),
        job_url=job_url,
        employer_name=normalize_employer_name(raw.get("company_name")),
        location=location,
        remote_type=remote_type,
        employment_type=_as_str_list(raw.get("job_types")),
        tags=_as_str_list(raw.get("tags")),
        description_full=description_full,
        published_at=_published_at(raw.get("created_at")),
        fetched_at=fetched_at,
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


def _has_next_page(payload: dict[str, Any]) -> bool:
    links = payload.get("links")
    if not isinstance(links, dict):
        return False
    return bool(cast("dict[str, object]", links).get("next"))


async def _fetch_page(
    client: AsyncHttpClient,
    *,
    base_url: str,
    page: int,
) -> dict[str, Any]:
    return await client.get_json(base_url, params={"page": page})


async def fetch_jobs(
    *,
    client: AsyncHttpClient,
    base_url: str,
    max_pages: int,
) -> list[NormalizedJob]:
    """Fetch and normalize jobs from Arbeitnow across ``1..max_pages``."""
    if max_pages < 1:
        return []

    fetched_at = datetime.now(tz=UTC)
    jobs: list[NormalizedJob] = []

    for page in range(1, max_pages + 1):
        payload = await _fetch_page(client, base_url=base_url, page=page)

        page_jobs = _dict_list(payload.get("data"))
        if not page_jobs:
            break

        for item in page_jobs:
            normalized = _normalize_job(item, fetched_at=fetched_at)
            if normalized is not None:
                jobs.append(normalized)
        if not _has_next_page(payload):
            break

    return jobs
