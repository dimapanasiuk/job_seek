"""Run one ParsingJob: pages → RawStore → skip fresh → batch upsert."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app import __version__
from app.clients import AsyncHttpClient
from app.config import Settings, get_settings
from app.providers.contract import FetchRequest, RawPage
from app.providers.errors import FatalError, RetryableError
from app.providers.registry import default_fetch_request, get_provider
from app.providers.util import matches_fetch_request
from app.repositories import jobs as jobs_repo
from app.repositories import parsing_jobs as parsing_jobs_repo
from app.schemas.normalized_job import NormalizedJob
from app.storage import get_raw_store, job_raw_ref, page_ref

if TYPE_CHECKING:
    from collections.abc import Collection

    from sqlalchemy.orm import Session

    from app.models.parsing_job import ParsingJob
    from app.providers.contract import Provider
    from app.storage.protocol import RawStore

logger = logging.getLogger(__name__)


@dataclass
class _RunState:
    fetched: int = 0
    created: int = 0
    updated: int = 0
    skipped_fresh: int = 0
    cursor: dict[str, Any] | None = None
    page_index: int = 0
    buffer: list[NormalizedJob] = field(default_factory=list[NormalizedJob])
    buffer_refs: dict[str, str] = field(default_factory=dict[str, str])


def _http_client_for(settings: Settings, provider_name: str) -> AsyncHttpClient:
    http = settings.http
    provider_cfg = settings.providers.get(provider_name)
    return AsyncHttpClient(
        user_agent=f"{settings.app_name}/{__version__}",
        timeout_connect=http.timeout_connect,
        timeout_read=http.timeout_read,
        timeout_total=http.timeout_total,
        max_retries=http.max_retries,
        max_concurrency=provider_cfg.max_concurrency,
        rate_limit_per_second=provider_cfg.rate_limit_per_second,
    )


def _request_from_params(
    provider_name: str,
    params: dict[str, Any],
    settings: Settings,
) -> FetchRequest:
    if params:
        return FetchRequest.model_validate(params)
    return default_fetch_request(provider_name, settings)


def _page_payload(page: RawPage) -> dict[str, Any]:
    return {
        "url": page.url,
        "params": page.params,
        "status_code": page.status_code,
        "fetched_at": page.fetched_at.isoformat(),
        "records": page.records,
    }


def _flush_buffer(
    session: Session,
    job: ParsingJob,
    state: _RunState,
    *,
    write_batch_size: int,
) -> None:
    if not state.buffer:
        return
    result = jobs_repo.upsert_jobs(
        session,
        state.buffer,
        chunk_size=write_batch_size,
        raw_refs=state.buffer_refs,
        commit=True,
    )
    state.created += int(result["created"])
    state.updated += int(result["updated"])
    state.buffer = []
    state.buffer_refs = {}
    parsing_jobs_repo.update_progress(
        session,
        job,
        cursor=state.cursor,
        fetched=state.fetched,
        created=state.created,
        updated=state.updated,
        skipped_fresh=state.skipped_fresh,
    )


def _normalize_page(
    provider: Provider,
    page: RawPage,
    request: FetchRequest,
    server_filters: Collection[str],
) -> list[tuple[int, NormalizedJob]]:
    out: list[tuple[int, NormalizedJob]] = []
    for index, raw in enumerate(page.records):
        norm = provider.normalize(raw, fetched_at=page.fetched_at)
        if norm is None:
            continue
        if not matches_fetch_request(norm, request, server_filters=server_filters):
            continue
        out.append((index, norm))
    return out


def _ingest_page(
    session: Session,
    job: ParsingJob,
    state: _RunState,
    *,
    provider_name: str,
    page: RawPage,
    normalized: list[tuple[int, NormalizedJob]],
    raw_store: RawStore,
    refresh_after_hours: int,
    write_batch_size: int,
) -> None:
    ref = page_ref(provider_name, job.id, state.page_index)
    raw_store.put(ref, _page_payload(page))
    state.page_index += 1

    now = datetime.now(tz=UTC)
    pending_ids = [norm.id for _, norm in normalized]
    state.fetched += len(normalized)
    refreshed_map = jobs_repo.get_last_refreshed_map(session, pending_ids)

    for index, norm in normalized:
        if jobs_repo.is_fresh(
            refreshed_map.get(norm.id),
            now=now,
            refresh_after_hours=refresh_after_hours,
        ):
            state.skipped_fresh += 1
            continue
        state.buffer.append(norm)
        state.buffer_refs[norm.id] = job_raw_ref(ref, index)
        if len(state.buffer) >= write_batch_size:
            _flush_buffer(session, job, state, write_batch_size=write_batch_size)

    state.cursor = page.next_cursor
    parsing_jobs_repo.update_progress(
        session,
        job,
        cursor=state.cursor,
        fetched=state.fetched,
        created=state.created,
        updated=state.updated,
        skipped_fresh=state.skipped_fresh,
    )


async def run_parsing_job(
    session: Session,
    parsing_job_id: int,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Execute one parsing job and return final counters.

    Resumes from ``ParsingJob.cursor`` when set. Skips jobs whose
    ``last_refreshed_at`` is within the provider's ``refresh_after_hours``.
    """
    settings = settings or get_settings()
    job = parsing_jobs_repo.get(session, parsing_job_id)
    if job is None:
        raise FatalError(f"parsing job not found: {parsing_job_id}")

    provider_name = job.provider
    provider_cfg = settings.providers.get(provider_name)
    request = _request_from_params(provider_name, job.params, settings)
    if not job.params:
        job.params = request.model_dump(mode="json")
        session.add(job)
        session.commit()

    parsing_jobs_repo.mark_running(session, job)
    session.refresh(job)

    raw_store = get_raw_store(settings)
    write_batch_size = max(1, provider_cfg.write_batch_size)
    state = _RunState(
        fetched=job.fetched,
        created=job.created,
        updated=job.updated,
        skipped_fresh=job.skipped_fresh,
        cursor=job.cursor,
        page_index=len(raw_store.list(f"{provider_name}/{job.id}/")),
    )

    try:
        async with _http_client_for(settings, provider_name) as client:
            provider = get_provider(provider_name, client, settings)
            server_filters = provider.effective_server_filters(request)

            async for page in provider.pages(request, cursor=state.cursor):
                normalized = _normalize_page(provider, page, request, server_filters)
                _ingest_page(
                    session,
                    job,
                    state,
                    provider_name=provider_name,
                    page=page,
                    normalized=normalized,
                    raw_store=raw_store,
                    refresh_after_hours=provider_cfg.refresh_after_hours,
                    write_batch_size=write_batch_size,
                )

            _flush_buffer(session, job, state, write_batch_size=write_batch_size)

        parsing_jobs_repo.mark_finished(session, job, status="done")
    except (RetryableError, FatalError, Exception) as exc:
        logger.exception("parsing job %s failed", parsing_job_id)
        try:
            _flush_buffer(session, job, state, write_batch_size=write_batch_size)
        except Exception:
            logger.exception(
                "parsing job %s failed while flushing buffer", parsing_job_id
            )
        parsing_jobs_repo.mark_finished(
            session,
            job,
            status="failed",
            error=str(exc),
        )
        raise

    return {
        "parsing_job_id": job.id,
        "provider": provider_name,
        "status": "done",
        "fetched": state.fetched,
        "created": state.created,
        "updated": state.updated,
        "skipped_fresh": state.skipped_fresh,
    }
