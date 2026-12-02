"""Location ORM model."""

from sqlalchemy import Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Location(Base):
    """Canonical country/region/city tuple shared across jobs."""

    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint(
            "country",
            "region",
            "city",
            name="uq_locations_country_region_city",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Empty string stands in for NULL so the unique constraint works in Postgres.
    country: Mapped[str] = mapped_column(Text, nullable=False, default="")
    region: Mapped[str] = mapped_column(Text, nullable=False, default="")
    city: Mapped[str] = mapped_column(Text, nullable=False, default="")
