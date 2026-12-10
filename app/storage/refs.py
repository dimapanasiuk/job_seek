"""Helpers for RawStore page keys and jobs.raw_ref strings."""

from __future__ import annotations


def assert_ref(ref: str) -> str:
    """Validate a storage object key; return it unchanged if valid.

    Keys are opaque POSIX-like paths: non-empty segments, no ``..``, no
    leading slash, no backslashes. Shared by builders and backends.
    """
    if not ref or ref.startswith(("/", "\\")) or "\\" in ref:
        raise ValueError(f"invalid ref: {ref!r}")
    parts = ref.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"invalid ref: {ref!r}")
    return ref


def page_ref(source: str, parsing_job_id: str | int, page: int) -> str:
    """Build a page object key: ``{source}/{parsing_job_id}/{page:04d}.json``."""
    if page < 0:
        raise ValueError(f"page must be >= 0, got {page}")
    return assert_ref(f"{source}/{parsing_job_id}/{page:04d}.json")


def job_raw_ref(page_key: str, index: int) -> str:
    """Build ``jobs.raw_ref``: ``{page_key}#{index}``."""
    if index < 0:
        raise ValueError(f"index must be >= 0, got {index}")
    if "#" in page_key:
        raise ValueError(f"page_key must not contain '#': {page_key!r}")
    assert_ref(page_key)
    return f"{page_key}#{index}"


def parse_job_raw_ref(raw_ref: str) -> tuple[str, int]:
    """Split ``jobs.raw_ref`` into ``(page_key, index)``."""
    page_key, sep, index_str = raw_ref.rpartition("#")
    if not sep or not page_key or not index_str:
        raise ValueError(f"invalid raw_ref: {raw_ref!r}")
    try:
        index = int(index_str)
    except ValueError as exc:
        raise ValueError(f"invalid raw_ref index: {raw_ref!r}") from exc
    if index < 0:
        raise ValueError(f"invalid raw_ref index: {raw_ref!r}")
    assert_ref(page_key)
    return page_key, index
