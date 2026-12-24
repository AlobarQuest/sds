"""The record's own backups, in the record: one entry for each good night (rules 11, 21, and 28).

`RecordBackedUp` says that the landlord stored a backup of the instance's own record, for the night
it was due, by the instance. Its entries are in the table of entries about a work, all under one
name for the client, `record_backups_work`, as an exposure's notice is
(`sds.orchestrator.exposures`). It isn't a piece of a client's work: it never moves through the
stages, so the runner never steps it, and no read of the client's works gives it out. An entry's
name is its night, so a night has one entry, however many times it's asked for.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sds.identity_and_secrets.values import Fingerprint
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.stages import Stage

RECORD_BACKUPS_WORK: Final = "record's backups: "


def record_backups_work(client: str) -> str:
    """The name the backups of `client`'s instance's record are kept under."""
    return RECORD_BACKUPS_WORK + json.dumps([client], ensure_ascii=False)


def is_the_records_backups(work: object) -> bool:
    return type(work) is str and work.startswith(RECORD_BACKUPS_WORK)


@dataclass(frozen=True, kw_only=True)
class RecordBackedUp(Entry):
    """A good night: the backup due at `night`, UTC, is stored. `time` is when its dump began,
    `size` the dump's bytes, and `sha256` its checksum, as the landlord gave them."""

    by_whom = frozenset({ActorKind.INSTANCE})

    night: datetime
    time: datetime
    size: int
    sha256: Fingerprint

    def __post_init__(self) -> None:
        super().__post_init__()
        if (self.stage, self.round) != (Stage.INTAKE, 1):
            raise ValueError("a record's backup stays at Intake, round 1")
        if type(self.night) is not datetime or self.night.tzinfo is not UTC:
            raise ValueError("a record's backup names its night, in UTC")
        if type(self.time) is not datetime or self.time.utcoffset() is None:
            raise ValueError("a record's backup says when it began, with a zone")
        if type(self.size) is not int or self.size < 1:
            raise ValueError("a record's backup says its size, at least 1 byte")
        if type(self.sha256) is not Fingerprint:
            raise ValueError("a record's backup says its SHA-256")

    @property
    def name(self) -> str:
        return self.night.isoformat()


def last_good_night(entries: Sequence[Entry]) -> datetime | None:
    """The latest night with a good backup, or None when there has never been one."""
    nights = (entry.night for entry in entries if type(entry) is RecordBackedUp)
    return max(nights, default=None)
