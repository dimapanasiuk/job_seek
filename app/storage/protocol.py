"""Backend-agnostic protocol for raw provider page storage."""

from __future__ import annotations

from typing import Any, Protocol


class RawStore(Protocol):
    """Store and retrieve serialized raw page payloads by opaque string refs."""

    def put(self, ref: str, payload: dict[str, Any]) -> None:
        """Write ``payload`` under ``ref``, overwriting if it already exists."""
        ...

    def get(self, ref: str) -> dict[str, Any]:
        """Return the payload previously stored under ``ref``.

        Raises:
            KeyError: if ``ref`` does not exist.
            TypeError: if the stored payload is not a JSON object.
        """
        ...

    def list(self, prefix: str) -> list[str]:
        """Return refs that start with ``prefix``, sorted ascending."""
        ...
