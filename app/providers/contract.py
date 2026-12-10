"""Provider contract: request, capabilities, raw pages, and Protocol."""

from __future__ import annotations

from datetime import datetime  # noqa: TC003 — required by Pydantic models at runtime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.schemas.normalized_job import NormalizedJob


class PaginationKind(StrEnum):
    PAGE = "page"
    CURSOR = "cursor"


class FetchRequest(BaseModel):
    """Canonical fetch parameters; JSON-serializable for parsing_jobs.params."""

    since: datetime | None = None
    location: str | None = None
    category: str | None = None
    max_pages: int | None = None
    page_size: int | None = None


class RawPage(BaseModel):
    """One upstream page of raw records plus request metadata for RawStore."""

    records: list[dict[str, Any]]
    url: str
    params: dict[str, str | int] = Field(default_factory=dict)
    status_code: int = 200
    fetched_at: datetime
    next_cursor: dict[str, Any] | None = None


class ProviderCapabilities(BaseModel):
    """What the upstream API supports natively."""

    server_filters: frozenset[str] = Field(default_factory=frozenset)
    pagination: PaginationKind
    sort_order: str = "newest"
    max_page_size: int


@runtime_checkable
class Provider(Protocol):
    """Async page iterator + normalize. HTTP client injected via constructor."""

    @property
    def name(self) -> str: ...

    @property
    def capabilities(self) -> ProviderCapabilities: ...

    def effective_server_filters(self, request: FetchRequest) -> frozenset[str]:
        """Filters actually applied upstream for this request (mapping may fail)."""
        ...

    def pages(
        self,
        request: FetchRequest,
        cursor: dict[str, Any] | None = None,
    ) -> AsyncIterator[RawPage]: ...

    def normalize(
        self,
        raw_record: dict[str, Any],
        *,
        fetched_at: datetime,
    ) -> NormalizedJob | None: ...
