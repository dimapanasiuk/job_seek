"""Shared normalize_* helpers for provider payloads."""

from __future__ import annotations

import re

from app.schemas.normalized_job import Grade, JobCategory, RemoteType

_CATEGORY_ALIASES: dict[str, JobCategory] = {
    "dev": JobCategory.DEV,
    "development": JobCategory.DEV,
    "software": JobCategory.DEV,
    "engineering": JobCategory.ENGINEERING,
    "engineer": JobCategory.ENGINEERING,
    "data": JobCategory.DATA,
    "data-science": JobCategory.DATA,
    "data science": JobCategory.DATA,
    "analytics": JobCategory.DATA,
    "design": JobCategory.DESIGN,
    "ux": JobCategory.DESIGN,
    "ui": JobCategory.DESIGN,
    "product": JobCategory.PRODUCT,
    "pm": JobCategory.PRODUCT,
    "marketing": JobCategory.MARKETING,
    "sales": JobCategory.SALES,
    "support": JobCategory.SUPPORT,
    "customer-support": JobCategory.SUPPORT,
    "customer success": JobCategory.SUPPORT,
    "hr": JobCategory.HR,
    "people": JobCategory.HR,
    "finance": JobCategory.FINANCE,
    "other": JobCategory.OTHER,
}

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


_LEGAL_SUFFIX_RE = re.compile(
    r",?\s*\b("
    r"inc|incorporated|llc|ltd|limited|gmbh|ag|corp|corporation|"
    r"co|plc|sa|bv|oy|ab|s\.?r\.?o\.?|pty"
    r")\.?\s*$",
    re.IGNORECASE,
)


def _strip_legal_suffixes(name: str) -> str:
    normalized = name.lower().strip()
    while True:
        stripped = _LEGAL_SUFFIX_RE.sub("", normalized).strip(" ,.")
        if stripped == normalized:
            return stripped
        normalized = stripped


def normalize_employer_name(value: object) -> tuple[str | None, str | None]:
    """Return (display_name, name_normalized). Empty -> (None, None).

    ``name_normalized`` is lowercase with common legal suffixes (Inc, GmbH, …)
    stripped so variants collapse to one employer row.
    """
    if value is None:
        return None, None
    text = str(value).strip()
    if not text:
        return None, None
    key = _strip_legal_suffixes(text)
    return text, key or text.lower()


def normalize_category(value: object) -> tuple[JobCategory | None, str | None]:
    """Map a provider/request category string to JobCategory. Unknown -> (None, warning)."""
    if value is None or value in ("", []):
        return None, None
    if isinstance(value, JobCategory):
        return value, None
    text = str(value).strip()
    if not text:
        return None, None
    key = text.lower().replace("_", "-")
    category = _CATEGORY_ALIASES.get(key)
    if category is not None:
        return category, None
    # Also try first token / slug without spaces
    slug = key.replace(" ", "-")
    category = _CATEGORY_ALIASES.get(slug)
    if category is not None:
        return category, None
    return None, f"unrecognized category: {text}"
