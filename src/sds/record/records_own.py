"""What the record holds of itself, in the table of entries about a work: its backups
(`sds.record.record_backups`) and the works deleted from it (`sds.record.works_deleted`), each under
a reserved name. Neither is a piece of a client's work: it never moves through the stages, so the
runner never steps it, it's no member's, and no read of the client's works gives it out."""

from collections.abc import Sequence
from typing import Final

from sds.orchestrator.entries import Entry
from sds.record.record_backups import RecordBackedUp, is_the_records_backups
from sds.record.works_deleted import WorkDeleted, is_the_works_deleted

RECORDS_OWN: Final = (RecordBackedUp, WorkDeleted)


def is_the_records_own(work: object) -> bool:
    return is_the_records_backups(work) or is_the_works_deleted(work)


def holds_only_the_records_own(entries: Sequence[Entry]) -> bool:
    """Whether each entry is of a kind the record holds of itself: so for none."""
    return all(type(entry) in RECORDS_OWN for entry in entries)
