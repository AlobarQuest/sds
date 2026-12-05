"""What the record gives for reading every work it holds. The "read the record" path uses it."""

from collections.abc import Sequence
from typing import Protocol

from sds.orchestrator.entries import Entry


class WorkList(Protocol):
    def works(self) -> Sequence[str]:
        """The name of every work the record holds an entry about, each once, in no set order."""
        ...

    def entries(self, work: str) -> Sequence[Entry]:
        """As `sds.orchestrator.record.Record.entries` says."""
        ...
