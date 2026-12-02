"""Filesystem-backed RawStore implementation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from app.storage.refs import assert_ref


class LocalDiskRawStore:
    """Persist raw page payloads as JSON files under a root directory.

    Object refs map 1:1 to relative paths under ``root``. The same ref scheme
    can later be reused as S3 object keys without changing callers.
    """

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def put(self, ref: str, payload: dict[str, Any]) -> None:
        path = self._resolve(ref)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    def get(self, ref: str) -> dict[str, Any]:
        path = self._resolve(ref)
        if not path.is_file():
            raise KeyError(ref)
        data: Any = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TypeError(f"raw payload for {ref!r} must be a JSON object")
        return cast("dict[str, Any]", data)

    def list(self, prefix: str) -> list[str]:
        refs: list[str] = []
        for path in self._root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(self._root).as_posix()
            if prefix and not rel.startswith(prefix):
                continue
            refs.append(rel)
        return sorted(refs)

    def _resolve(self, ref: str) -> Path:
        assert_ref(ref)
        path = (self._root / ref).resolve()
        try:
            path.relative_to(self._root)
        except ValueError as exc:
            raise ValueError(f"invalid ref: {ref!r}") from exc
        return path
