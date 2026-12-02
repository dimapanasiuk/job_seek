"""Shared helpers for provider payload parsing (DRY across sources)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

import httpx

from app.normalize import normalize_category
from app.providers.errors import FatalError, RetryableError
from app.schemas.normalized_job import JobCategory, NormalizedJob

if TYPE_CHECKING:
    from app.providers.contract import FetchRequest

NormalizeFn = Callable[[dict[str, Any]], NormalizedJob | None]

_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_SERVER_ERROR = 500
_MIN_CATEGORY_TOKEN_LEN = 2


def optional_str(value: object) -> str | None:
    """Strip to a non-empty string, else None."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def as_str_list(value: object) -> list[str] | None:
    """Coerce str or list into a non-empty list[str], else None."""
    if isinstance(value, str):
        return [value] if value else None
    if not isinstance(value, list):
        return None
    items = [str(item) for item in cast("list[object]", value) if item is not None]
    return items or None


def as_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def dict_list(value: object) -> list[dict[str, Any]]:
    """Keep only dict items from a list payload field."""
    if not isinstance(value, list):
        return []
    return [
        cast("dict[str, Any]", item)
        for item in cast("list[object]", value)
        if isinstance(item, dict)
    ]


def ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def parse_unix_timestamp(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return ensure_aware(value)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=UTC)
    return None


def parse_iso_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return ensure_aware(value)
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        return ensure_aware(datetime.fromisoformat(normalized))
    except ValueError:
        return None


def jobs_from_page(
    page_jobs: list[dict[str, Any]],
    *,
    normalize: NormalizeFn,
) -> list[NormalizedJob]:
    """Normalize raw page items, dropping records that fail required fields."""
    return [job for item in page_jobs if (job := normalize(item)) is not None]


def first_normalized_category(
    values: Iterable[str] | None,
    *,
    skip_other: bool = False,
) -> str | None:
    """Return the first value that maps to a JobCategory, else None."""
    if not values:
        return None
    for value in values:
        category, _warning = normalize_category(value)
        if category is None:
            continue
        if skip_other and category is JobCategory.OTHER:
            continue
        return category.value
    return None


def map_http_error(exc: BaseException) -> RetryableError | FatalError:
    """Map httpx / parse failures to provider RetryableError or FatalError."""
    if isinstance(exc, httpx.TransportError):
        err: RetryableError | FatalError = RetryableError(
            f"upstream transport error: {exc}"
        )
    elif isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status == _HTTP_TOO_MANY_REQUESTS or status >= _HTTP_SERVER_ERROR:
            err = RetryableError(f"upstream status {status}")
        else:
            err = FatalError(f"upstream status {status}")
    elif isinstance(exc, (TypeError, ValueError)):
        err = FatalError(f"invalid upstream payload: {exc}")
    else:
        err = FatalError(f"provider failure: {exc}")
    err.__cause__ = exc
    return err


def _location_haystack(job: NormalizedJob) -> str:
    parts: list[str] = []
    if job.location is not None:
        parts.extend(
            part
            for part in (job.location.country, job.location.region, job.location.city)
            if part
        )
    if job.remote_regions:
        parts.extend(job.remote_regions)
    return " ".join(parts).lower()


def _category_haystack(job: NormalizedJob) -> str:
    parts: list[str] = []
    if job.category:
        parts.append(job.category)
    if job.industry:
        parts.extend(job.industry)
    if job.tags:
        parts.extend(job.tags)
    if job.title:
        parts.append(job.title)
    return " ".join(parts).lower()


def matches_fetch_request(
    job: NormalizedJob,
    request: FetchRequest,
    *,
    server_filters: Collection[str],
) -> bool:
    """Apply client-side filters for fields the upstream did not filter."""
    if request.since is not None:
        if job.published_at is None:
            return False
        published = job.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        since = request.since
        if since.tzinfo is None:
            since = since.replace(tzinfo=UTC)
        if published < since:
            return False

    if request.location and "location" not in server_filters:
        needle = request.location.strip().lower()
        if needle and needle not in _location_haystack(job):
            return False

    if request.category and "category" not in server_filters:
        category, _warning = normalize_category(request.category)
        needle = (category.value if category else request.category).strip().lower()
        if needle:
            hay = _category_haystack(job)
            if needle not in hay:
                aliases = needle.replace("-", " ").split()
                if not any(
                    token in hay
                    for token in aliases
                    if len(token) >= _MIN_CATEGORY_TOKEN_LEN
                ):
                    return False

    return True
