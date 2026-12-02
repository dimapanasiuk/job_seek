"""Known job board sources."""

from enum import StrEnum


class JobSource(StrEnum):
    """External providers we sync from."""

    ARBEITNOW = "arbeitnow"
    JOBICY = "jobicy"
