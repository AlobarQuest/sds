"""The temporary secret a rotation's work holds, read from its record: the one home of where its ID
is kept (the Warden, 2026-12-03: in the work's record, not in settings).

It reads only entries, so the stage contract can name the temporary secret as what Watch and report
may delete (rule 25) without importing a stage's code.
"""

from collections.abc import Sequence

from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.rotation_call import Outcome, Step, ask, read_reply
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Replied
from sds.orchestrator.place import rotation_of
from sds.orchestrator.stages import Stage


def temporary_made(work: str, entries: Sequence[Entry]) -> str | None:
    """The temporary secret's ID that Make's latest done reply gave the work, or None when Make
    made none. A reply a person gave never counts (rule 16)."""
    rotation = rotation_of(work, entries)
    if rotation is None:
        return None
    asks = {
        (entry.round, entry.call.name): entry.call.ask
        for entry in entries
        if isinstance(entry, Called)
        and (entry.work, entry.stage) == (work, Stage.MAKE)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == MODULE
    }
    found = None
    for entry in entries:
        if not (
            isinstance(entry, Replied)
            and (entry.work, entry.stage) == (work, Stage.MAKE)
            and asks.get((entry.round, entry.call_name)) == ask(Step.MAKE, rotation.secret)
            and entry.stood_in_for is None
            and entry.by.kind is ActorKind.MODULE
        ):
            continue
        answer = read_reply(Step.MAKE, rotation.secret, None, entry.reply.data)
        if answer.outcome is Outcome.DONE:
            found = answer.temporary
    return found
