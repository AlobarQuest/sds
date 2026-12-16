"""Which of Release's writes landed in a round, and what it put on the default branch: the one home
of that fact (build quality 1).

It's read from the round's Release entries alone, in the record's order: the first reply, by the
module itself (rule 16), to a write of Release's that landed, done, merged, or already there, read
strictly against its own call's ask (rule 30).

`sds.release.failing_before` reads which write landed. Watch and report reads `merge_commit`: when
the write merged through a pull request, the app runs the merge commit, whose files Release matched
with the candidate's (rule 27), and the rollback reverts it, in place of the candidate's commit.
"""

from collections.abc import Sequence

from sds.modules.github import put_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.write_answers import Put, PutAnswer
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Replied
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import by_the_module


def release_entries(entries: Sequence[Entry], work: str, round: int) -> list[Entry]:
    """`work`'s Release entries in `round`, in the record's order."""
    return [
        entry
        for entry in entries
        if (entry.work, entry.stage, entry.round) == (work, Stage.RELEASE, round)
    ]


def landed(here: Sequence[Entry]) -> tuple[Replied, PutAnswer] | None:
    """The first reply in `here`, Release's entries in one round, to a write that landed, with its
    answer. None: no write landed."""
    asks = {
        entry.name: entry.call
        for entry in here
        if isinstance(entry, Called) and isinstance(entry.call, ModuleCall)
    }
    for entry in here:
        if isinstance(entry, Replied):
            answer = _landed(entry, asks)
            if answer is not None:
                return entry, answer
    return None


def merge_commit(entries: Sequence[Entry], work: str, round: int) -> str | None:
    """The merge commit, when Release's write in `round` merged `work`'s candidate through a pull
    request. None: no write landed, or the one that did put the candidate's commit itself."""
    found = landed(release_entries(entries, work, round))
    if found is None or found[1].answer is not Put.MERGED:
        return None
    return found[1].commit


def _landed(entry: Replied, asks: dict[str, ModuleCall]) -> PutAnswer | None:
    """The answer, when `entry` is the module's own reply to a write that landed."""
    call = asks.get(entry.call_name)
    if not by_the_module(entry) or call is None or call.module != GITHUB:
        return None
    try:
        candidate, verified = put_call.asked(call.ask)
        answer = put_call.read_reply(entry.reply.data, candidate, verified)
    except (ValueError, CouldntCheck):
        # Not swallowed: another GitHub call, or a write's reply that can't be read, isn't a
        # write that landed, so it's passed over.
        return None
    return answer if answer.answer in put_call.HOLDS_A_COMMIT else None
