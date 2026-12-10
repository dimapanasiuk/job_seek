"""Arbeitnow job board provider."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

from app.normalize import normalize_employer_name, normalize_remote_type
from app.providers.contract import (
    FetchRequest,
    PaginationKind,
    ProviderCapabilities,
    RawPage,
)
from app.providers.source import JobSource
from app.providers.util import (
    as_str_list,
    dict_list,
    first_normalized_category,
    map_http_error,
    optional_str,
    parse_unix_timestamp,
)
from app.schemas.normalized_job import JobLocation, NormalizedJob

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.clients import AsyncHttpClient

logger = logging.getLogger(__name__)

SOURCE = JobSource.ARBEITNOW
BASE_URL = "https://www.arbeitnow.com/api/job-board-api"

CAPABILITIES = ProviderCapabilities(
    server_filters=frozenset(),
    pagination=PaginationKind.PAGE,
    sort_order="newest",
    max_page_size=300,
)


class ArbeitnowProvider:
    """Arbeitnow provider: page pagination; all FetchRequest filters are client-side."""

    def __init__(
        self,
        client: AsyncHttpClient,
        *,
        base_url: str = BASE_URL,
    ) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")

    @property
    def name(self) -> str:
        return SOURCE.value

    @property
    def capabilities(self) -> ProviderCapabilities:
        return CAPABILITIES

    def normalize(
        self,
        raw_record: dict[str, Any],
        *,
        fetched_at: datetime,
    ) -> NormalizedJob | None:
        """Map an Arbeitnow payload item to NormalizedJob."""
        external_id = _external_id(raw_record)
        title = optional_str(raw_record.get("title"))
        if external_id is None or title is None:
            return None

        warnings: list[str] = []
        remote_type, remote_warning = normalize_remote_type(raw_record.get("remote"))
        if remote_warning:
            warnings.append(remote_warning)

        location: JobLocation | None = None
        location_text = optional_str(raw_record.get("location"))
        if location_text is not None:
            location = JobLocation(city=location_text)
            warnings.append("arbeitnow location has no ISO country; stored as city")

        tags = as_str_list(raw_record.get("tags"))
        description = raw_record.get("description")
        return NormalizedJob(
            source=SOURCE,
            external_id=external_id,
            title=title,
            job_url=optional_str(raw_record.get("url")),
            employer_name=normalize_employer_name(raw_record.get("company_name"))[0],
            location=location,
            remote_type=remote_type,
            category=first_normalized_category(tags, skip_other=True),
            employment_type=as_str_list(raw_record.get("job_types")),
            tags=tags,
            description_full=str(description) if description is not None else None,
            published_at=parse_unix_timestamp(raw_record.get("created_at")),
            fetched_at=fetched_at,
            warnings=warnings,
        )

    def effective_server_filters(self, request: FetchRequest) -> frozenset[str]:
        """Arbeitnow has no server-side FetchRequest filters."""
        _ = request
        return frozenset()

    async def pages(
        self,
        request: FetchRequest,
        cursor: dict[str, Any] | None = None,
    ) -> AsyncIterator[RawPage]:
        """Yield raw Arbeitnow pages. Filters are applied by the consumer client-side."""
        _warn_client_filters(request)

        max_pages = request.max_pages if request.max_pages is not None else 1
        if max_pages < 1:
            return

        start_page = 1
        if cursor is not None:
            raw_page = cursor.get("page")
            if isinstance(raw_page, int) and raw_page >= 1:
                start_page = raw_page
            elif raw_page is not None:
                raise map_http_error(
                    ValueError(f"invalid arbeitnow cursor page: {raw_page}")
                )

        for offset in range(max_pages):
            page = start_page + offset
            params: dict[str, str | int] = {"page": page}
            fetched_at = datetime.now(tz=UTC)
            try:
                payload = await self._client.get_json(self._base_url, params=params)
            except Exception as exc:
                raise map_http_error(exc) from exc

            records = dict_list(payload.get("data"))
            next_cursor: dict[str, Any] | None = None
            if records and _has_next_page(payload):
                next_cursor = {"page": page + 1}

            yield RawPage(
                records=records,
                url=self._base_url,
                params=params,
                status_code=200,
                fetched_at=fetched_at,
                next_cursor=next_cursor,
            )

            if not records or next_cursor is None:
                break


def _external_id(raw: dict[str, Any]) -> str | None:
    return optional_str(raw.get("slug")) or optional_str(raw.get("url"))


def _has_next_page(payload: dict[str, Any]) -> bool:
    links = payload.get("links")
    if not isinstance(links, dict):
        return False
    return bool(cast("dict[str, object]", links).get("next"))


def _warn_client_filters(request: FetchRequest) -> None:
    if request.since is not None:
        logger.warning(
            "arbeitnow does not support since server-side; filtering client-side"
        )
    if request.location:
        logger.warning(
            "arbeitnow does not support location server-side; filtering client-side"
        )
    if request.category:
        logger.warning(
            "arbeitnow does not support category server-side; filtering client-side"
        )
