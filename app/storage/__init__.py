"""Raw provider response storage."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.storage.local import LocalDiskRawStore
from app.storage.protocol import RawStore
from app.storage.refs import assert_ref, job_raw_ref, page_ref, parse_job_raw_ref

if TYPE_CHECKING:
    from app.config import Settings

__all__ = [
    "LocalDiskRawStore",
    "RawStore",
    "assert_ref",
    "get_raw_store",
    "job_raw_ref",
    "page_ref",
    "parse_job_raw_ref",
]


def get_raw_store(settings: Settings) -> RawStore:
    """Return the configured RawStore (local disk for now)."""
    return LocalDiskRawStore(settings.raw_store_root)
