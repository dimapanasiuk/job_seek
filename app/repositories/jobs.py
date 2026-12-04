"""PostgreSQL persistence for synced jobs."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, String, func, or_, select, update
from sqlalchemy import cast as sa_cast
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select
from sqlalchemy.types import Text

from app.models.job import Job
from app.normalize import normalize_employer_name
from app.repositories.employers import get_or_create_employer
from app.repositories.locations import get_or_create_location
from app.schemas.jobs import JobsListParams
from app.schemas.normalized_job import NormalizedJob, RemoteType


def _to_normalized(row: Job) -> NormalizedJob:
    return NormalizedJob.model_validate(row.to_dict())


def count_jobs(session: Session) -> int:
    """Return the total number of stored jobs."""
    return int(session.scalar(select(func.count()).select_from(Job)) or 0)


def max_updated_at(session: Session) -> str | None:
    """Return the latest job `updated_at` as an ISO timestamp, if any."""
    value = session.scalar(select(func.max(Job.updated_at)))
    if value is None:
        return None
    return value.isoformat()


def get_last_refreshed_map(
    session: Session,
    ids: Sequence[str],
) -> dict[str, datetime | None]:
    """Return ``id -> last_refreshed_at`` for the given job ids."""
    if not ids:
        return {}
    stmt = select(Job.id, Job.last_refreshed_at).where(Job.id.in_(ids))
    return dict(session.execute(stmt).all())


def is_fresh(
    last_refreshed_at: datetime | None,
    *,
    now: datetime,
    refresh_after_hours: int,
) -> bool:
    """True when the job was refreshed within ``refresh_after_hours``."""
    if last_refreshed_at is None:
        return False
    refreshed = last_refreshed_at
    if refreshed.tzinfo is None:
        refreshed = refreshed.replace(tzinfo=UTC)
    return now - refreshed < timedelta(hours=refresh_after_hours)


def _execute_rowcount(session: Session, statement: Any) -> int:
    result = session.execute(statement)
    return int(getattr(result, "rowcount", 0) or 0)


def touch_last_seen(
    session: Session,
    ids: Sequence[str],
    *,
    now: datetime | None = None,
    commit: bool = True,
) -> int:
    """Bump ``last_seen_at`` and reopen (``closed_at=NULL``) for seen job ids."""
    if not ids:
        return 0
    seen_at = now or datetime.now(tz=UTC)
    unique_ids = list(dict.fromkeys(ids))
    updated = _execute_rowcount(
        session,
        update(Job)
        .where(Job.id.in_(unique_ids))
        .values(last_seen_at=seen_at, closed_at=None),
    )
    if commit:
        session.commit()
    return updated


def close_missing(
    session: Session,
    *,
    source: str,
    seen_before: datetime,
    now: datetime | None = None,
    commit: bool = True,
) -> int:
    """Close open jobs for ``source`` not seen at/after ``seen_before``."""
    closed_at = now or datetime.now(tz=UTC)
    updated = _execute_rowcount(
        session,
        update(Job)
        .where(
            Job.source == source,
            Job.closed_at.is_(None),
            or_(Job.last_seen_at.is_(None), Job.last_seen_at < seen_before),
        )
        .values(closed_at=closed_at),
    )
    if commit:
        session.commit()
    return updated


def _row_from_job(
    session: Session,
    job: NormalizedJob,
    *,
    now: datetime,
    employer_cache: dict[str, int | None],
    location_cache: dict[tuple[str, str, str], int | None],
    raw_ref: str | None = None,
) -> dict[str, Any] | None:
    if not job.external_id or not job.title:
        return None

    _, employer_key = normalize_employer_name(job.employer_name)
    if employer_key is not None and employer_key in employer_cache:
        employer_id = employer_cache[employer_key]
    else:
        employer_id = get_or_create_employer(
            session,
            name=job.employer_name,
            url=job.employer_url,
        )
        if employer_key is not None:
            employer_cache[employer_key] = employer_id

    loc = job.location
    location_key = (
        (loc.country or "").strip() if loc else "",
        (loc.region or "").strip() if loc else "",
        (loc.city or "").strip() if loc else "",
    )
    if location_key in location_cache:
        location_id = location_cache[location_key]
    else:
        location_id = get_or_create_location(session, loc)
        if any(location_key):
            location_cache[location_key] = location_id

    row = job.model_dump(mode="python")
    if row.get("remote_type") is not None:
        row["remote_type"] = str(row["remote_type"])
    if row.get("grade") is not None:
        row["grade"] = str(row["grade"])
    row["employer_id"] = employer_id
    row["location_id"] = location_id
    row["first_seen_at"] = now
    row["last_refreshed_at"] = now
    row["last_seen_at"] = now
    row["closed_at"] = None
    row["raw_ref"] = raw_ref
    row["updated_at"] = now
    return row


def _dedupe_rows_by_id(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the last row for each job id (stable against ON CONFLICT duplicates)."""
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_id[str(row["id"])] = row
    return list(by_id.values())


_UPSERT_COLUMNS = (
    "source",
    "external_id",
    "title",
    "job_url",
    "apply_url",
    "employer_id",
    "employer_name",
    "employer_url",
    "employer_logo",
    "location_id",
    "location",
    "remote_type",
    "remote_regions",
    "category",
    "grade",
    "employment_type",
    "industry",
    "tags",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_period",
    "description_full",
    "description_short",
    "published_at",
    "source_updated_at",
    "fetched_at",
    "last_refreshed_at",
    "last_seen_at",
    "closed_at",
    "raw_ref",
    "extra",
    "warnings",
    "updated_at",
)


def _existing_ids(session: Session, ids: Sequence[str]) -> set[str]:
    if not ids:
        return set()
    stmt = select(Job.id).where(Job.id.in_(ids))
    return set(session.scalars(stmt).all())


def _upsert_chunk(session: Session, rows: list[dict[str, Any]]) -> None:
    stmt = insert(Job).values(rows)
    update_cols: dict[str, ColumnElement[Any]] = {
        column: getattr(stmt.excluded, column) for column in _UPSERT_COLUMNS
    }
    # first_seen_at is insert-only — never overwrite on conflict.
    session.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=update_cols))


def upsert_jobs(
    session: Session,
    incoming: list[NormalizedJob],
    *,
    chunk_size: int = 100,
    raw_refs: dict[str, str] | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Merge incoming jobs by id in chunks and return sync metadata.

    Returns ``created`` / ``updated`` counts based on id existence before write.
    Optional ``raw_refs`` maps job id -> RawStore job_raw_ref.
    """
    now = datetime.now(tz=UTC)
    refs = raw_refs or {}
    employer_cache: dict[str, int | None] = {}
    location_cache: dict[tuple[str, str, str], int | None] = {}
    rows = _dedupe_rows_by_id(
        [
            values
            for job in incoming
            if (
                values := _row_from_job(
                    session,
                    job,
                    now=now,
                    employer_cache=employer_cache,
                    location_cache=location_cache,
                    raw_ref=refs.get(job.id),
                )
            )
            is not None
        ]
    )
    size = max(1, chunk_size)
    created = 0
    updated = 0
    for start in range(0, len(rows), size):
        chunk = rows[start : start + size]
        chunk_ids = [str(row["id"]) for row in chunk]
        existing = _existing_ids(session, chunk_ids)
        created += sum(1 for job_id in chunk_ids if job_id not in existing)
        updated += sum(1 for job_id in chunk_ids if job_id in existing)
        _upsert_chunk(session, chunk)
        if commit:
            session.commit()

    return {
        "updated_at": max_updated_at(session) or now.isoformat(),
        "stored": count_jobs(session),
        "created": created,
        "updated": updated,
    }


def _filter_clauses(params: JobsListParams) -> list[ColumnElement[bool]]:
    clauses: list[ColumnElement[bool]] = []

    if params.q is not None:
        pattern = f"%{params.q}%"
        clauses.append(or_(Job.title.ilike(pattern), Job.employer_name.ilike(pattern)))

    if params.location is not None:
        pattern = f"%{params.location}%"
        clauses.append(sa_cast(Job.location, String).ilike(pattern))

    if params.remote is not None:
        if params.remote:
            clauses.append(Job.remote_type == RemoteType.REMOTE.value)
        else:
            clauses.append(Job.remote_type == RemoteType.ONSITE.value)

    if params.tag is not None:
        tag_pattern = f"%{params.tag}%"
        tag_element = func.jsonb_array_elements_text(Job.tags).table_valued("value")
        clauses.append(
            select(1)
            .select_from(tag_element)
            .where(sa_cast(tag_element.c.value, Text).ilike(tag_pattern))
            .correlate(Job)
            .exists()
        )

    return clauses


def _filtered_select(params: JobsListParams) -> Select[Any]:
    stmt: Select[Any] = select(Job)
    for clause in _filter_clauses(params):
        stmt = stmt.where(clause)
    return stmt


def list_jobs(
    session: Session,
    params: JobsListParams,
) -> dict[str, Any]:
    """Return a filtered, paginated page of jobs plus list metadata."""
    filtered = _filtered_select(params)
    total = int(
        session.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    )
    offset = (params.page - 1) * params.limit
    page_rows = session.scalars(
        filtered.order_by(Job.updated_at.desc(), Job.id)
        .offset(offset)
        .limit(params.limit)
    ).all()

    return {
        "updated_at": max_updated_at(session),
        "total": total,
        "jobs": [_to_normalized(row) for row in page_rows],
    }


def get_job(session: Session, job_id: str) -> NormalizedJob | None:
    """Return one job by id, or None if missing."""
    row = session.get(Job, job_id)
    if row is None:
        return None
    return _to_normalized(row)
