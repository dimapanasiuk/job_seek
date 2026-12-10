"""Persistence for parsing_jobs (one provider fetch run)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app.models.parsing_job import ParsingJob

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def create(
    session: Session,
    *,
    provider: str,
    params: dict[str, Any] | None = None,
) -> ParsingJob:
    """Insert a pending parsing job and flush so ``id`` is available."""
    job = ParsingJob(
        provider=provider,
        params=params or {},
        status="pending",
    )
    session.add(job)
    session.flush()
    return job


def get(session: Session, parsing_job_id: int) -> ParsingJob | None:
    """Return a parsing job by id, or None."""
    return session.get(ParsingJob, parsing_job_id)


def mark_running(session: Session, job: ParsingJob) -> None:
    """Mark the job as running and set ``started_at`` if unset."""
    job.status = "running"
    if job.started_at is None:
        job.started_at = datetime.now(tz=UTC)
    session.add(job)
    session.commit()


def update_progress(
    session: Session,
    job: ParsingJob,
    *,
    cursor: dict[str, Any] | None,
    fetched: int,
    created: int,
    updated: int,
    skipped_fresh: int,
) -> None:
    """Persist cursor and counters after a successful batch commit."""
    job.cursor = cursor
    job.fetched = fetched
    job.created = created
    job.updated = updated
    job.skipped_fresh = skipped_fresh
    session.add(job)
    session.commit()


def mark_finished(
    session: Session,
    job: ParsingJob,
    *,
    status: str,
    error: str | None = None,
) -> None:
    """Set terminal status and ``finished_at``."""
    job.status = status
    job.error = error
    job.finished_at = datetime.now(tz=UTC)
    session.add(job)
    session.commit()
