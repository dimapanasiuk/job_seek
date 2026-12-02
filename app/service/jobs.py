"""Jobs business logic."""

import asyncio
import logging
from typing import Any

from sqlalchemy.orm import Session

from app import __version__
from app.clients import AsyncHttpClient
from app.config import Settings, get_settings
from app.exceptions import NotFoundError, UpstreamUnavailableError
from app.providers import JobSource, arbeitnow, jobicy
from app.repositories import jobs as jobs_repo
from app.schemas.jobs import (
    JobResponse,
    JobsListParams,
    JobsListResponse,
    SyncResponse,
)
from app.schemas.normalized_job import NormalizedJob

logger = logging.getLogger(__name__)


def _http_client(settings: Settings) -> AsyncHttpClient:
    return AsyncHttpClient(
        user_agent=f"{settings.app_name}/{__version__}",
        timeout_connect=settings.http_timeout_connect,
        timeout_read=settings.http_timeout_read,
        timeout_total=settings.http_timeout_total,
        max_retries=settings.http_max_retries,
        max_concurrency=settings.http_max_concurrency,
    )


def _provider_fetches(
    settings: Settings, client: AsyncHttpClient
) -> list[tuple[JobSource, Any]]:
    """Build (source, coroutine) pairs for a sync run."""
    return [
        (
            JobSource.ARBEITNOW,
            arbeitnow.fetch_jobs(
                client=client,
                base_url=settings.arbeitnow_base_url,
                max_pages=settings.arbeitnow_max_pages,
            ),
        ),
        (
            JobSource.JOBICY,
            jobicy.fetch_jobs(
                client=client,
                base_url=settings.jobicy_base_url,
                max_pages=settings.jobicy_max_pages,
                count=settings.jobicy_count,
            ),
        ),
    ]


async def _collect_from_providers(
    settings: Settings,
    client: AsyncHttpClient,
) -> tuple[list[NormalizedJob], dict[str, int]]:
    fetches = _provider_fetches(settings, client)
    results = await asyncio.gather(
        *(coro for _, coro in fetches),
        return_exceptions=True,
    )

    fetched: list[NormalizedJob] = []
    by_source: dict[str, int] = {}
    errors: list[str] = []

    for (source, _), result in zip(fetches, results, strict=True):
        if isinstance(result, BaseException):
            logger.error("%s sync failed", source, exc_info=result)
            errors.append(source)
            by_source[source] = 0
            continue

        by_source[source] = len(result)
        fetched.extend(result)

    if errors and not fetched:
        raise UpstreamUnavailableError(
            "Failed to fetch jobs from all providers",
            details={"failed": errors},
        )

    if errors:
        logger.warning("Partial sync; failed providers: %s", ", ".join(errors))

    return fetched, by_source


async def sync_jobs(session: Session) -> SyncResponse:
    """Fetch jobs from all providers and upsert them into PostgreSQL."""
    settings = get_settings()
    async with _http_client(settings) as client:
        fetched, by_source = await _collect_from_providers(settings, client)
    # Sync Session must stay on the request thread; HTTP wait was the long part.
    result = jobs_repo.upsert_jobs(
        session,
        fetched,
        chunk_size=settings.upsert_chunk_size,
    )
    return SyncResponse(
        fetched=len(fetched),
        stored=int(result["stored"]),
        updated_at=result.get("updated_at"),
        by_source=by_source,
    )


def list_jobs(session: Session, params: JobsListParams) -> JobsListResponse:
    """Return a page of jobs from PostgreSQL."""
    result = jobs_repo.list_jobs(session, params)
    jobs = result["jobs"]
    total = int(result["total"])
    offset = (params.page - 1) * params.limit
    return JobsListResponse(
        updated_at=result.get("updated_at"),
        page=params.page,
        limit=params.limit,
        total=total,
        has_more=offset + len(jobs) < total,
        count=len(jobs),
        jobs=jobs,
    )


def get_job(session: Session, job_id: str) -> JobResponse:
    """Return one job by id from PostgreSQL."""
    job = jobs_repo.get_job(session, job_id)
    if job is None:
        raise NotFoundError(
            f"Job not found: {job_id}",
            details={"job_id": job_id},
        )
    return JobResponse(job=job)
