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

        Adding a `Replied` checks the reply, wherever it comes from. It raises, without repeating
        the reply, when there's no `Called` for it in the record, or when `calls.reply_problem`
        gives a problem with it.

        Adding a `Stuck` raises, without repeating it, when the record holds no `Replied` of its
        call name at its work, stage, and round. Adding a `Retried` raises, without repeating it,
        when the record holds no entry of a kind `entries.RETRY_NAMES` gives for its stage, of its
        name, at its work, stage, and round: a `DraftTried` at Propose; a `Stuck`, a `Replied`, or
        a `Stopped` at Make, at Release, or at Watch and report; a `Replied` or a `Stopped` at
        Verify. A stop's name (`entries.names_a_stop_at`) names a `Stopped` alone.
        Adding a `Cancelled` at Watch and report raises, without repeating it, unless the record
        holds a `Held` at its work, stage, and round, and no `Lifted` there: the client cancels held
        work from the hold (`sds.record.cancelled_check`).

        An entry that holds a secret's shape (`sds.checks.secret_shapes`) raises, without repeating
        it, and nothing is added. That's checked before whether it's a repeat, so a repeat of a
        stored entry that holds one raises too.
        """
        ...
