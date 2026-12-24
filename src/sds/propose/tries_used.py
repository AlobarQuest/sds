"""The tries of Propose's draft call that a round has used, counted from the record (rule 21).

The Warden's retry at Propose gives the round its tries again, so only the tries after the last one
count. The draft station reads this to know whether it may send, and the Warden's retry
(`sds.orchestrator.retrying`) to know whether every try is used, each with the value of the one
setting that says how many a draft gets (`sds.propose.draft_tries`).
"""

from collections.abc import Sequence

from sds.orchestrator.entries import DraftTried, Entry
from sds.orchestrator.place import retried_here
from sds.orchestrator.stages import Stage


def tries_of(entries: Sequence[Entry], round: int) -> tuple[DraftTried, ...]:
    """Every try in the round, before and after a retry, in the order they were added."""
    return tuple(entry for entry in entries if type(entry) is DraftTried and entry.round == round)


def every_try_is_used(entries: Sequence[Entry], round: int, draft_tries: int) -> bool:
    """Whether the round has used `draft_tries` tries since the Warden's last retry of it."""
    retries = retried_here(entries, Stage.PROPOSE, round)
    before = 0
    if retries:
        at = next(number for number, entry in enumerate(entries) if entry is retries[-1])
        before = len(tries_of(entries[:at], round))
    return len(tries_of(entries, round)) - before >= draft_tries
