"""Shared normalize_* helpers for provider payloads."""

from __future__ import annotations

import re

from app.schemas.normalized_job import Grade, RemoteType

_GRADE_ALIASES: dict[str, Grade] = {
    "intern": Grade.INTERN,
    "internship": Grade.INTERN,
    "junior": Grade.JUNIOR,
    "entry": Grade.JUNIOR,
    "entry level": Grade.JUNIOR,
    "entry-level": Grade.JUNIOR,
    "mid": Grade.MIDDLE,
    "mid-level": Grade.MIDDLE,
    "mid level": Grade.MIDDLE,
    "middle": Grade.MIDDLE,
    "intermediate": Grade.MIDDLE,
    "senior": Grade.SENIOR,
    "sr": Grade.SENIOR,
    "sr.": Grade.SENIOR,
    "lead": Grade.LEAD,
    "staff": Grade.STAFF,
    "principal": Grade.PRINCIPAL,
    "director": Grade.DIRECTOR,
    "executive": Grade.EXECUTIVE,
    "vp": Grade.EXECUTIVE,
    "c-level": Grade.EXECUTIVE,
    "any": Grade.OTHER,
}

_REMOTE_MAP: dict[str, RemoteType] = {
    "remote": RemoteType.REMOTE,
    "fully remote": RemoteType.REMOTE,
    "work from home": RemoteType.REMOTE,
    "wfh": RemoteType.REMOTE,
    "onsite": RemoteType.ONSITE,
    "on-site": RemoteType.ONSITE,
    "on site": RemoteType.ONSITE,
    "office": RemoteType.ONSITE,
    "hybrid": RemoteType.HYBRID,
    "unknown": RemoteType.UNKNOWN,
    "n/a": RemoteType.UNKNOWN,
    "na": RemoteType.UNKNOWN,
}


def normalize_grade(value: object) -> tuple[Grade | None, str | None]:
    """Map a provider grade string to Grade. Unknown -> (None, warning)."""
    if value is None:
        return None, None
    text = str(value).strip()
    if not text:
        return None, None
    key = text.lower()
    grade = _GRADE_ALIASES.get(key)
    if grade is not None:
        return grade, None
    first = re.split(r"[\s/,|+]+", key, maxsplit=1)[0]
    grade = _GRADE_ALIASES.get(first)
    if grade is not None:
        return grade, None
    return None, f"unrecognized grade: {text}"


def normalize_remote_type(value: object) -> tuple[RemoteType, str | None]:
    """Map bool/str remote hints. Missing data -> unknown (never invent remote)."""
    if value is None:
        return RemoteType.UNKNOWN, None
    if isinstance(value, bool):
        return (RemoteType.REMOTE if value else RemoteType.ONSITE), None
    text = str(value).strip().lower()
    if not text:
        return RemoteType.UNKNOWN, None
    mapped = _REMOTE_MAP.get(text)
    if mapped is not None:
        return mapped, None
    return RemoteType.UNKNOWN, f"unrecognized remote_type: {value}"


def normalize_employer_name(value: object) -> str | None:
    """Trim employer name; deeper Inc/GmbH stripping is a later step."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def normalize_category(_value: object) -> tuple[None, str | None]:
    """Category taxonomy not defined yet — always None."""
    if _value is None or _value in ("", []):
        return None, None
    return None, "category mapping not implemented"
