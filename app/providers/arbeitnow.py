"""Arbeitnow job board API client."""

from datetime import UTC, datetime
from typing import Any, cast

from app.clients import AsyncHttpClient
from app.normalize import normalize_employer_name, normalize_remote_type
from app.providers.source import JobSource
from app.providers.util import (
    as_str_list,
    dict_list,
    jobs_from_page,
    optional_str,
    parse_unix_timestamp,
)
from app.schemas.normalized_job import JobLocation, NormalizedJob

SOURCE = JobSource.ARBEITNOW


def _external_id(raw: dict[str, Any]) -> str | None:
    return optional_str(raw.get("slug")) or optional_str(raw.get("url"))


def _normalize_job(
    raw: dict[str, Any], *, fetched_at: datetime
) -> NormalizedJob | None:
    """Map an Arbeitnow payload item to NormalizedJob."""
    external_id = _external_id(raw)
    title = optional_str(raw.get("title"))
    if external_id is None or title is None:
        return None

    warnings: list[str] = []
    remote_type, remote_warning = normalize_remote_type(raw.get("remote"))
    if remote_warning:
        warnings.append(remote_warning)

    location: JobLocation | None = None
    location_text = optional_str(raw.get("location"))
    if location_text is not None:
        location = JobLocation(city=location_text)
        warnings.append("arbeitnow location has no ISO country; stored as city")

    description = raw.get("description")
    return NormalizedJob(
        source=SOURCE,
        external_id=external_id,
        title=title,
        job_url=optional_str(raw.get("url")),
        employer_name=normalize_employer_name(raw.get("company_name"))[0],
        location=location,
        remote_type=remote_type,
        employment_type=as_str_list(raw.get("job_types")),
        tags=as_str_list(raw.get("tags")),
        description_full=str(description) if description is not None else None,
        published_at=parse_unix_timestamp(raw.get("created_at")),
        fetched_at=fetched_at,
        warnings=warnings,
    )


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
        page_jobs = dict_list(payload.get("data"))
        if not page_jobs:
            break

        jobs.extend(
            jobs_from_page(
                page_jobs,
                normalize=lambda item: _normalize_job(item, fetched_at=fetched_at),
            )
        )
        if not _has_next_page(payload):
            break

    return jobs
