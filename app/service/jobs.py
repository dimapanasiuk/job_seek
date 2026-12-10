"""Jobs business logic."""

import logging

from sqlalchemy.orm import Session

from app.config import get_settings
from app.exceptions import NotFoundError, UpstreamUnavailableError
from app.providers.errors import FatalError, RetryableError
from app.providers.registry import default_fetch_request, list_provider_names
from app.repositories import jobs as jobs_repo
from app.repositories import parsing_jobs as parsing_jobs_repo
from app.runner import run_parsing_job
from app.schemas.jobs import (
    JobResponse,
    JobsListParams,
    JobsListResponse,
    SyncResponse,
)

logger = logging.getLogger(__name__)


async def sync_jobs(session: Session) -> SyncResponse:
    """Fetch jobs from all providers via parsing-job runner (sequential)."""
    settings = get_settings()
    names = list_provider_names()

    total_fetched = 0
    total_created = 0
    total_updated = 0
    total_skipped = 0
    by_source: dict[str, int] = {}
    errors: list[str] = []

    for name in names:
        request = default_fetch_request(name, settings)
        parsing_job = parsing_jobs_repo.create(
            session,
            provider=name,
            params=request.model_dump(mode="json"),
        )
        session.commit()

        try:
            result = await run_parsing_job(
                session,
                parsing_job.id,
                settings=settings,
            )
        except (RetryableError, FatalError, Exception):
            logger.exception("%s sync failed", name)
            errors.append(name)
            by_source[name] = 0
            # Re-read counters if the runner persisted a partial failure.
            session.refresh(parsing_job)
            total_fetched += parsing_job.fetched
            total_created += parsing_job.created
            total_updated += parsing_job.updated
            total_skipped += parsing_job.skipped_fresh
            continue

        by_source[name] = int(result["fetched"])
        total_fetched += int(result["fetched"])
        total_created += int(result["created"])
        total_updated += int(result["updated"])
        total_skipped += int(result["skipped_fresh"])

    if errors and total_fetched == 0 and total_skipped == 0:
        raise UpstreamUnavailableError(
            "Failed to fetch jobs from all providers",
            details={"failed": errors},
        )

    if errors:
        logger.warning("Partial sync; failed providers: %s", ", ".join(errors))

    return SyncResponse(
        fetched=total_fetched,
        stored=jobs_repo.count_jobs(session),
        created=total_created,
        updated=total_updated,
        skipped_fresh=total_skipped,
        updated_at=jobs_repo.max_updated_at(session),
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
