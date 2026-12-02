"""Shared helpers for provider payload parsing (DRY across sources)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

from app.schemas.normalized_job import NormalizedJob

NormalizeFn = Callable[[dict[str, Any]], NormalizedJob | None]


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
