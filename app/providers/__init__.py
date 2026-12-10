"""External job board providers and contract."""

from app.providers.contract import (
    FetchRequest,
    PaginationKind,
    Provider,
    ProviderCapabilities,
    RawPage,
)
from app.providers.errors import FatalError, ProviderError, RetryableError
from app.providers.registry import get_provider, list_provider_names, list_providers
from app.providers.source import JobSource

__all__ = [
    "FatalError",
    "FetchRequest",
    "JobSource",
    "PaginationKind",
    "Provider",
    "ProviderCapabilities",
    "ProviderError",
    "RawPage",
    "RetryableError",
    "get_provider",
    "list_provider_names",
    "list_providers",
]
