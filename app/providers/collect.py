"""Collect NormalizedJob lists from a Provider (adapter until parsing-job runner)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.providers.util import matches_fetch_request

if TYPE_CHECKING:
    from app.providers.contract import FetchRequest, Provider
    from app.schemas.normalized_job import NormalizedJob


async def collect_normalized(
    provider: Provider,
    request: FetchRequest,
) -> list[NormalizedJob]:
    """Iterate pages, normalize, apply client-side filters not handled upstream."""
    jobs: list[NormalizedJob] = []
    server_filters = provider.effective_server_filters(request)
    async for page in provider.pages(request):
        for raw in page.records:
            job = provider.normalize(raw, fetched_at=page.fetched_at)
            if job is None:
                continue
            if not matches_fetch_request(job, request, server_filters=server_filters):
                continue
            jobs.append(job)
    return jobs
