"""Jobicy remote jobs provider."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app.normalize import normalize_category, normalize_employer_name, normalize_grade
from app.providers.contract import (
    FetchRequest,
    PaginationKind,
    ProviderCapabilities,
    RawPage,
)
from app.providers.source import JobSource
from app.providers.util import (
    as_float,
    as_str_list,
    dict_list,
    first_normalized_category,
    map_http_error,
    optional_str,
    parse_iso_datetime,
)
from app.schemas.normalized_job import (
    JobCategory,
    JobLocation,
    NormalizedJob,
    RemoteType,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.clients import AsyncHttpClient

logger = logging.getLogger(__name__)

SOURCE = JobSource.JOBICY
BASE_URL = "https://jobicy.com/api/jobs"

# Canonical category -> Jobicy industry slug (server filter).
_CATEGORY_TO_INDUSTRY: dict[JobCategory, str] = {
    JobCategory.DEV: "engineering",
    JobCategory.ENGINEERING: "engineering",
    JobCategory.DATA: "data-science",
    JobCategory.DESIGN: "design",
    JobCategory.PRODUCT: "product",
    JobCategory.MARKETING: "marketing",
    JobCategory.SALES: "sales",
    JobCategory.SUPPORT: "supporting",
    JobCategory.HR: "hr",
    JobCategory.FINANCE: "finance",
}

# Location request token -> Jobicy geo slug. Unknown -> client-side filter.
_LOCATION_TO_GEO: dict[str, str] = {
    "usa": "usa",
    "us": "usa",
    "united states": "usa",
    "canada": "canada",
    "europe": "europe",
    "eu": "europe",
    "uk": "united-kingdom",
    "united kingdom": "united-kingdom",
    "germany": "germany",
    "berlin": "germany",
    "apac": "apac",
    "latam": "latam",
    "anywhere": "anywhere",
    "worldwide": "anywhere",
}

CAPABILITIES = ProviderCapabilities(
    server_filters=frozenset({"location", "category"}),
    pagination=PaginationKind.CURSOR,
    sort_order="newest",
    max_page_size=100,
)


def clamp_page_size(requested: int) -> int:
    """Clamp to Jobicy public API limits (1..max_page_size)."""
    return max(1, min(requested, CAPABILITIES.max_page_size))


class JobicyProvider:
    """Jobicy provider: cursor pagination; geo/industry on server when mappable."""

    def __init__(
        self,
        client: AsyncHttpClient,
        *,
        base_url: str = BASE_URL,
        default_page_size: int = 100,
    ) -> None:
        self._client = client
        self._base_url = base_url.rstrip("/")
        self._default_page_size = clamp_page_size(default_page_size)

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
        """Map a Jobicy payload item to NormalizedJob."""
        external_id = _external_id(raw_record)
        title = optional_str(raw_record.get("jobTitle"))
        if external_id is None or title is None:
            return None

        warnings: list[str] = [
            "jobicy has no remote field; remote_type=unknown",
        ]

        grade, grade_warning = normalize_grade(raw_record.get("jobLevel"))
        if grade_warning:
            warnings.append(grade_warning)

        remote_regions: list[str] | None = None
        location: JobLocation | None = None
        geo_text = optional_str(raw_record.get("jobGeo"))
        if geo_text is not None:
            remote_regions = [geo_text]
            location = JobLocation(region=geo_text)
            warnings.append(
                "jobicy jobGeo stored as remote_regions/region; not ISO location"
            )

        industry = as_str_list(raw_record.get("jobIndustry"))

        description_full = (
            str(raw_record["jobDescription"])
            if raw_record.get("jobDescription") is not None
            else None
        )
        description_short = (
            str(raw_record["jobExcerpt"])
            if raw_record.get("jobExcerpt") is not None
            else None
        )
        if description_full is None and description_short is not None:
            warnings.append("description_full missing; only excerpt available")

        company_slug = optional_str(raw_record.get("companySlug"))
        employer_url = (
            f"https://jobicy.com/company/{company_slug}" if company_slug else None
        )

        extra: dict[str, Any] = {}
        expiry = raw_record.get("expiryDate")
        if expiry not in (None, ""):
            extra["expiry_date"] = expiry

        return NormalizedJob(
            source=SOURCE,
            external_id=external_id,
            title=title,
            job_url=optional_str(raw_record.get("url")),
            employer_name=normalize_employer_name(raw_record.get("companyName"))[0],
            employer_url=employer_url,
            employer_logo=optional_str(raw_record.get("companyLogo")),
            location=location,
            remote_type=RemoteType.UNKNOWN,
            remote_regions=remote_regions,
            category=first_normalized_category(industry),
            grade=grade,
            employment_type=as_str_list(raw_record.get("jobType")),
            industry=industry,
            tags=None,
            salary_min=as_float(raw_record.get("salaryMin")),
            salary_max=as_float(raw_record.get("salaryMax")),
            salary_currency=optional_str(raw_record.get("salaryCurrency")),
            salary_period=optional_str(raw_record.get("salaryPeriod")),
            description_full=description_full,
            description_short=description_short,
            published_at=parse_iso_datetime(raw_record.get("pubDate")),
            fetched_at=fetched_at,
            extra=extra,
            warnings=warnings,
        )

    async def pages(
        self,
        request: FetchRequest,
        cursor: dict[str, Any] | None = None,
    ) -> AsyncIterator[RawPage]:
        """Yield raw Jobicy pages with server-side geo/industry when mapped."""
        max_pages = request.max_pages if request.max_pages is not None else 1
        if max_pages < 1:
            return

        page_size = clamp_page_size(
            request.page_size
            if request.page_size is not None
            else self._default_page_size
        )

        params = self._build_params(request, page_size=page_size)
        token: str | None = None
        if cursor is not None:
            raw_token = cursor.get("cursor")
            if isinstance(raw_token, str) and raw_token:
                token = raw_token
            elif raw_token is not None:
                raise map_http_error(ValueError(f"invalid jobicy cursor: {raw_token}"))

        if request.since is not None:
            logger.warning(
                "jobicy does not support since server-side; filtering client-side"
            )

        for _ in range(max_pages):
            query: dict[str, str | int] = dict(params)
            if token:
                query["cursor"] = token

            fetched_at = datetime.now(tz=UTC)
            try:
                payload = await self._client.get_json(self._base_url, params=query)
            except Exception as exc:
                raise map_http_error(exc) from exc

            records = dict_list(payload.get("jobs"))
            next_cursor_token = payload.get("nextCursor")
            has_more = bool(payload.get("hasMore"))
            next_cursor: dict[str, Any] | None = None
            if has_more and isinstance(next_cursor_token, str) and next_cursor_token:
                next_cursor = {"cursor": next_cursor_token}

            yield RawPage(
                records=records,
                url=self._base_url,
                params=query,
                status_code=200,
                fetched_at=fetched_at,
                next_cursor=next_cursor,
            )

            if not records or next_cursor is None:
                break
            token = next_cursor["cursor"]

    def effective_server_filters(self, request: FetchRequest) -> frozenset[str]:
        """Server filters actually applied for this request (mapping succeeded)."""
        applied: set[str] = set()
        if request.location and _map_geo(request.location) is not None:
            applied.add("location")
        if request.category and _map_industry(request.category) is not None:
            applied.add("category")
        return frozenset(applied)

    def _build_params(
        self,
        request: FetchRequest,
        *,
        page_size: int,
    ) -> dict[str, str | int]:
        params: dict[str, str | int] = {"count": page_size}

        if request.location:
            geo = _map_geo(request.location)
            if geo is not None:
                params["geo"] = geo
            else:
                logger.warning(
                    "jobicy location %r has no geo slug; filtering client-side",
                    request.location,
                )

        if request.category:
            industry = _map_industry(request.category)
            if industry is not None:
                params["industry"] = industry
            else:
                logger.warning(
                    "jobicy category %r has no industry slug; filtering client-side",
                    request.category,
                )

        return params


def _external_id(raw: dict[str, Any]) -> str | None:
    return (
        optional_str(raw.get("id"))
        or optional_str(raw.get("jobSlug"))
        or optional_str(raw.get("url"))
    )


def _map_geo(location: str) -> str | None:
    key = location.strip().lower()
    return _LOCATION_TO_GEO.get(key)


def _map_industry(category: str) -> str | None:
    cat, _warning = normalize_category(category)
    if cat is None:
        return None
    return _CATEGORY_TO_INDUSTRY.get(cat)
