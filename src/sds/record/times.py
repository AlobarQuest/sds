"""Keep a time and its zone, and give back the same two.

The database keeps the moment and drops the zone, so the zone has a column of its own: an offset for
a fixed zone, or a name for a named one.
"""

from datetime import UTC, datetime, timezone
from zoneinfo import ZoneInfo


def zone_of(at: datetime) -> str:
    if type(at.tzinfo) is timezone:
        return (
            datetime(2000, 1, 1, tzinfo=at.tzinfo).isoformat().removeprefix("2000-01-01T00:00:00")
        )
    if type(at.tzinfo) is ZoneInfo and at.tzinfo.key is not None:
        return at.tzinfo.key
    raise ValueError("its time's zone can't be kept")


def moment_of(at: datetime) -> datetime:
    return at.astimezone(UTC)


def time_at(moment: datetime, zone: str) -> datetime:
    if zone.startswith(("+", "-")):
        return moment.astimezone(datetime.fromisoformat(f"2000-01-01T00:00:00{zone}").tzinfo)
    return moment.astimezone(ZoneInfo(zone))


def is_same_time(one: datetime, other: datetime) -> bool:
    """The same moment, in the same zone, shown the same way."""
    return _shown(one) == _shown(other)


def _shown(at: datetime) -> tuple[object, ...]:
    return at.replace(tzinfo=None, fold=0), at.utcoffset(), zone_of(at)
