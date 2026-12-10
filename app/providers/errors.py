"""Provider-layer errors (distinct from FastAPI AppError)."""


class ProviderError(Exception):
    """Base error raised by providers."""


class RetryableError(ProviderError):
    """Transient upstream failure; caller may retry the parsing job later."""


class FatalError(ProviderError):
    """Non-retryable failure (bad request, unsupported response, etc.)."""
