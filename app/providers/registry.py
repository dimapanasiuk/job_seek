"""Provider registry — factories instead of hardcoding in service."""

from __future__ import annotations

from collections.abc import Callable

from app.clients import AsyncHttpClient
from app.config import Settings
from app.providers.arbeitnow import ArbeitnowProvider
from app.providers.contract import FetchRequest, Provider
from app.providers.errors import FatalError
from app.providers.jobicy import JobicyProvider, clamp_page_size
from app.providers.source import JobSource

ProviderFactory = Callable[[AsyncHttpClient, Settings], Provider]

_PROVIDER_ORDER = (JobSource.ARBEITNOW.value, JobSource.JOBICY.value)


def _jobicy_page_size(settings: Settings) -> int:
    raw = settings.providers.jobicy.page_size
    return clamp_page_size(100 if raw is None else raw)


def _make_arbeitnow(client: AsyncHttpClient, _settings: Settings) -> Provider:
    return ArbeitnowProvider(client)


def _make_jobicy(client: AsyncHttpClient, settings: Settings) -> Provider:
    return JobicyProvider(client, default_page_size=_jobicy_page_size(settings))


PROVIDER_FACTORIES: dict[str, ProviderFactory] = {
    JobSource.ARBEITNOW.value: _make_arbeitnow,
    JobSource.JOBICY.value: _make_jobicy,
}


def get_provider(
    name: str,
    client: AsyncHttpClient,
    settings: Settings,
) -> Provider:
    """Construct a provider by name. Raises FatalError if unknown."""
    factory = PROVIDER_FACTORIES.get(name)
    if factory is None:
        known = ", ".join(sorted(PROVIDER_FACTORIES))
        raise FatalError(f"unknown provider {name!r}; known: {known}")
    return factory(client, settings)


def list_provider_names() -> list[str]:
    """Registered provider names in stable JobSource order."""
    names: list[str] = []
    for name in (*_PROVIDER_ORDER, *PROVIDER_FACTORIES):
        if name in PROVIDER_FACTORIES and name not in names:
            names.append(name)
    return names


def list_providers(
    client: AsyncHttpClient,
    settings: Settings,
) -> list[Provider]:
    """Instantiate all registered providers (stable order by JobSource)."""
    return [get_provider(name, client, settings) for name in list_provider_names()]


def default_fetch_request(provider_name: str, settings: Settings) -> FetchRequest:
    """Build a FetchRequest with page limits from nested provider settings."""
    try:
        cfg = settings.providers.get(provider_name)
    except KeyError:
        return FetchRequest()

    if provider_name == JobSource.JOBICY.value:
        return FetchRequest(
            max_pages=cfg.max_pages,
            page_size=_jobicy_page_size(settings),
        )
    return FetchRequest(max_pages=cfg.max_pages)
