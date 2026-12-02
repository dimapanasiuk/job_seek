"""Get-or-create persistence for locations."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.location import Location
from app.schemas.normalized_job import JobLocation


def _part(value: str | None) -> str:
    return (value or "").strip()


def get_or_create_location(
    session: Session,
    location: JobLocation | None,
) -> int | None:
    """Resolve location_id by country/region/city; empty tuple -> None."""
    if location is None:
        return None

    country_key = _part(location.country)
    region_key = _part(location.region)
    city_key = _part(location.city)
    if not country_key and not region_key and not city_key:
        return None

    def _lookup() -> int | None:
        found = session.scalar(
            select(Location.id).where(
                Location.country == country_key,
                Location.region == region_key,
                Location.city == city_key,
            )
        )
        return int(found) if found is not None else None

    existing_id = _lookup()
    if existing_id is not None:
        return existing_id

    stmt = (
        insert(Location)
        .values(country=country_key, region=region_key, city=city_key)
        .on_conflict_do_nothing(index_elements=["country", "region", "city"])
        .returning(Location.id)
    )
    inserted_id = session.scalar(stmt)
    if inserted_id is not None:
        return int(inserted_id)
    return _lookup()
