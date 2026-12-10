"""Shared async HTTP client on top of httpx."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import TYPE_CHECKING, Any, Self, cast

import httpx

if TYPE_CHECKING:
    from types import TracebackType

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class AsyncHttpClient:
    """Thin wrapper around ``httpx.AsyncClient`` with retries and concurrency."""

    def __init__(
        self,
        *,
        user_agent: str,
        timeout_connect: float,
        timeout_read: float,
        timeout_total: float,
        max_retries: int = 3,
        max_concurrency: int = 4,
        rate_limit_per_second: float | None = None,
        backoff_base: float = 0.5,
        backoff_cap: float = 30.0,
    ) -> None:
        self._max_retries = max(0, max_retries)
        self._backoff_base = backoff_base
        self._backoff_cap = backoff_cap
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))
        if rate_limit_per_second is not None and rate_limit_per_second > 0:
            self._min_interval: float | None = 1.0 / rate_limit_per_second
        else:
            self._min_interval = None
        self._rate_lock = asyncio.Lock()
        self._next_allowed_at = 0.0
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout_total,
                connect=timeout_connect,
                read=timeout_read,
            ),
            headers={"User-Agent": user_agent},
            follow_redirects=True,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the underlying httpx client."""
        await self._client.aclose()

    async def get_json(
        self,
        url: str,
        *,
        params: dict[str, str | int] | None = None,
    ) -> dict[str, Any]:
        """GET ``url`` and return a JSON object, with retries on transient errors."""
        last_error: BaseException | None = None
        attempts = self._max_retries + 1

        for attempt in range(attempts):
            started = time.perf_counter()
            try:
                await self._acquire_rate_slot()
                async with self._semaphore:
                    response = await self._client.get(url, params=params)
            except httpx.TransportError as exc:
                last_error = exc
                duration_ms = (time.perf_counter() - started) * 1000
                logger.warning(
                    "HTTP GET failed url=%s attempt=%s/%s duration_ms=%.1f error=%s",
                    url,
                    attempt + 1,
                    attempts,
                    duration_ms,
                    exc,
                )
                if attempt + 1 >= attempts:
                    break
                await self._sleep_backoff(attempt, retry_after=None)
                continue

            duration_ms = (time.perf_counter() - started) * 1000
            body_size = len(response.content)
            logger.info(
                "HTTP GET url=%s status=%s duration_ms=%.1f bytes=%s attempt=%s/%s",
                str(response.url),
                response.status_code,
                duration_ms,
                body_size,
                attempt + 1,
                attempts,
            )

            if response.status_code in _RETRYABLE_STATUS:
                last_error = httpx.HTTPStatusError(
                    f"Retryable status {response.status_code}",
                    request=response.request,
                    response=response,
                )
                if attempt + 1 >= attempts:
                    response.raise_for_status()
                retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                await self._sleep_backoff(attempt, retry_after=retry_after)
                continue

            response.raise_for_status()
            payload = cast("object", response.json())
            if not isinstance(payload, dict):
                msg = f"Expected JSON object from {url}, got {type(payload).__name__}"
                raise TypeError(msg)
            return cast("dict[str, Any]", payload)

        assert last_error is not None
        raise last_error

    async def _acquire_rate_slot(self) -> None:
        """Wait so request starts are spaced by ``1 / rate_limit_per_second``."""
        if self._min_interval is None:
            return
        async with self._rate_lock:
            now = time.monotonic()
            wait = self._next_allowed_at - now
            if wait > 0:
                await asyncio.sleep(wait)
                now = time.monotonic()
            self._next_allowed_at = now + self._min_interval

    async def _sleep_backoff(
        self,
        attempt: int,
        *,
        retry_after: float | None,
    ) -> None:
        if retry_after is not None:
            delay = retry_after
        else:
            exp = self._backoff_base * (2**attempt)
            delay = min(self._backoff_cap, exp) * (0.5 + random.random())
        await asyncio.sleep(delay)


def _parse_retry_after(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    if seconds < 0:
        return None
    return seconds
