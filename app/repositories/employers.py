"""Get-or-create persistence for employers."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.employer import Employer
from app.normalize import normalize_employer_name


def get_or_create_employer(
    session: Session,
    *,
    name: str | None,
    url: str | None = None,
) -> int | None:
    """Resolve employer_id by normalized name; insert if missing."""
    display, name_normalized = normalize_employer_name(name)
    if display is None or name_normalized is None:
        return None

    def _lookup() -> int | None:
        found = session.scalar(
            select(Employer.id).where(Employer.name_normalized == name_normalized)
        )
        return int(found) if found is not None else None

    existing_id = _lookup()
    if existing_id is not None:
        if url:
            employer = session.get(Employer, existing_id)
            if employer is not None and not employer.url:
                employer.url = url
        return existing_id

    stmt = (
        insert(Employer)
        .values(name=display, name_normalized=name_normalized, url=url)
        .on_conflict_do_nothing(index_elements=["name_normalized"])
        .returning(Employer.id)
    )
    inserted_id = session.scalar(stmt)
    if inserted_id is not None:
        return int(inserted_id)
    return _lookup()
