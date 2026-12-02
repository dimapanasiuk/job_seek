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

PROVIDER_FACTORIES: dict[str, ProviderFactory] = {
    JobSource.ARBEITNOW.value: lambda client, settings: ArbeitnowProvider(
        client,
        base_url=settings.arbeitnow_base_url,
    ),
    JobSource.JOBICY.value: lambda client, settings: JobicyProvider(
        client,
        base_url=settings.jobicy_base_url,
        default_page_size=clamp_page_size(settings.jobicy_count),
    ),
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


def list_providers(
    client: AsyncHttpClient,
    settings: Settings,
) -> list[Provider]:
    """Instantiate all registered providers (stable order by JobSource)."""
    order = [JobSource.ARBEITNOW.value, JobSource.JOBICY.value]
    providers: list[Provider] = []
    for name in order:
        factory = PROVIDER_FACTORIES.get(name)
        if factory is not None:
            providers.append(factory(client, settings))
    # Include any extra registered names not in the preferred order.
    for name, factory in PROVIDER_FACTORIES.items():
        if name not in order:
            providers.append(factory(client, settings))
    return providers


def default_fetch_request(provider_name: str, settings: Settings) -> FetchRequest:
    """Build a FetchRequest with page limits from flat Settings (sync default)."""
    if provider_name == JobSource.ARBEITNOW.value:
        return FetchRequest(max_pages=settings.arbeitnow_max_pages)
    if provider_name == JobSource.JOBICY.value:
        return FetchRequest(
            max_pages=settings.jobicy_max_pages,
            page_size=clamp_page_size(settings.jobicy_count),
        )
    return FetchRequest()
