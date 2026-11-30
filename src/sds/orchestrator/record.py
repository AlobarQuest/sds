"""What the orchestrator needs from the record. The record's area meets this."""

from collections.abc import Sequence
from typing import Protocol

from sds.orchestrator.entries import Entry


class Record(Protocol):
    def entries(self, work: str) -> Sequence[Entry]:
        """Every entry about the work, in the order they were added. No entry: an empty one."""
        ...

    def add(self, entry: Entry) -> None:
        """Add the entry, as one act.

        A repeat adds nothing, and a conflicting entry raises: `entries.is_repeat` says which. No
        entry is ever changed or removed.
        """
        ...
