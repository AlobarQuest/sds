"""The works the Warden deleted, in the record: one entry for each (rules 11 and 28).

`WorkDeleted` says that the Warden deleted one work's rows, the separate way (rule 28): who did,
when, and how many entries went. It holds nothing of what was deleted, the work's name included. Its
entries are in the table of entries about a work, all under one name for the client,
`works_deleted_work`, as the record's own backups are (`sds.record.record_backups`), since some
works name no member. It isn't a piece of a client's work. An entry's name is when it was deleted.

SDS reads this kind, and nothing writes one yet. `sds.record.last_release` fails code that does
before the last release reads it (rule 29).
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.stages import Stage

WORKS_DELETED_WORK: Final = "works deleted: "


def works_deleted_work(client: str) -> str:
    """The name the deletions from `client`'s record are kept under."""
    return WORKS_DELETED_WORK + json.dumps([client], ensure_ascii=False)


def is_the_works_deleted(work: object) -> bool:
    return type(work) is str and work.startswith(WORKS_DELETED_WORK)


@dataclass(frozen=True, kw_only=True)
class WorkDeleted(Entry):
    """The Warden deleted one work's rows, `entries` of them, at `deleted_at`, in UTC."""

    by_whom = frozenset({ActorKind.WARDEN})

    deleted_at: datetime
    entries: int

    def __post_init__(self) -> None:
        super().__post_init__()
        if (self.stage, self.round) != (Stage.INTAKE, 1):
            raise ValueError("a deletion stays at Intake, round 1")
        if type(self.deleted_at) is not datetime or self.deleted_at.tzinfo is not UTC:
            raise ValueError("a deletion says when it was made, in UTC")
        if type(self.entries) is not int or self.entries < 1:
            raise ValueError("a deletion says how many entries it deleted, at least 1")

    @property
    def name(self) -> str:
        return self.deleted_at.isoformat()
