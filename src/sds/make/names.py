"""The names of Make's calls for a dependency update, in the order the stage asks them, and the
names each has in a round.

The calls are in two steps, for the Warden's retry (`this_round.chain_after_retries`): the head read
and the spec form; then the launch's start and every call after it, since a retry of any of them
starts a new launch (D-165). The lock read is asked only when the round's write found nothing to
write, and the removal after the write or after the lock read. The install and the round's write
are each asked again while they answer still running (`still_running`), so each has more asks
named than the round has replies, and one of them has no reply. Each ask after the first waits a
pause (`step_ask_pause`).
"""

from typing import Final

from sds.make.still_running import ask_names
from sds.modules.github import head_call
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.this_round import chain_after_retries

# Each call's name is what it asks.
HEAD: Final = head_call.ASKED
SPEC_FORM: Final = "the form of the dependency's spec in the member's manifest at the head"
START: Final = "the launch's start at the head"
INSTALL: Final = "the install of the dependency's new version in the launch"
CLOSE: Final = "the close of the launch's network"
WRITE: Final = "the round's write from the launch"
LOCK: Final = "the dependency's locked version at the head"
REMOVE: Final = "the launch's removal"

STEPS: Final = ((HEAD, SPEC_FORM), (START, INSTALL, CLOSE, WRITE, LOCK, REMOVE))
ASKED_WHILE_RUNNING: Final = frozenset({INSTALL, WRITE})


def in_round(given: Given) -> dict[str, tuple[str, ...]]:
    """Each call, by its name above, and the names of its asks in this round, in order: one ask,
    or for a call asked while it's running, one more than this round's replies."""
    replies = sum(1 for replied in given.replies() if replied.round == given.round)
    asks = {
        call: ask_names(call, replies + 1) if call in ASKED_WHILE_RUNNING else (call,)
        for step in STEPS
        for call in step
    }
    steps = tuple(tuple(name for call in step for name in asks[call]) for step in STEPS)
    named = iter(chain_after_retries(given, steps))
    return {call: tuple(next(named) for _ in names) for call, names in asks.items()}
