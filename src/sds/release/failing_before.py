"""Whether the member's app was failing its health check before Release's merge: the one home of
that fact (D-154; build quality 1).

The read that counts is the health read Release asked last before the write that merged: in the
round's Release entries, in the record's order, the first reply to the write that put the candidate
on the default branch, done or already there, and the latest health read called before that write
was. A later write that answers already there, after the Warden's retry, never moves it: the merge
had landed, so a health read asked before it read the app after the merge. Each reply is read
again from the record alone, strictly, against what its own call asked (rule 30).

True is failed, by the module itself; False is passed. None is couldn't check, never false (build
quality 2): no write merged, no health read came before it, its reply isn't in, a person gave it
(rule 16), its ask or reply can't be read, or the module couldn't check.

Watch and report's health read after the set time (`sds.watch_and_report.health_after`) reads it
when that read fails, and keeps its answer in the error it raises, to tell a failure that was
already there from one the change brought.
"""

from collections.abc import Sequence

from sds.checks.result import Answer
from sds.modules.github import put_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.health import call as health
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Replied
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import by_the_module


def failing_before_the_merge(entries: Sequence[Entry], work: str, round: int) -> bool | None:
    """Whether `work`'s app failed its health read before Release's merge in `round`. None:
    couldn't check."""
    here = [
        entry
        for entry in entries
        if (entry.work, entry.stage, entry.round) == (work, Stage.RELEASE, round)
    ]
    called = [
        (n, entry, entry.call)
        for n, entry in enumerate(here)
        if isinstance(entry, Called) and isinstance(entry.call, ModuleCall)
    ]
    asks = {entry.name: call for _, entry, call in called}
    merged = next(
        (entry for entry in here if isinstance(entry, Replied) and _merged(entry, asks)), None
    )
    if merged is None:
        return None
    write = next(n for n, entry, _ in called if entry.name == merged.call_name)
    read = next(
        (call for n, _, call in reversed(called) if n < write and call.module == health.MODULE),
        None,
    )
    if read is None:
        return None
    replied = next(
        (entry for entry in here if isinstance(entry, Replied) and entry.call_name == read.name),
        None,
    )
    return None if replied is None else _failed(read.ask, replied)


def _merged(entry: Replied, asks: dict[str, ModuleCall]) -> bool:
    """Whether `entry` is the module's own reply to the write that put the candidate on the
    default branch, read strictly against its call's own ask."""
    if not by_the_module(entry):
        return False
    call = asks.get(entry.call_name)
    if call is None or call.module != GITHUB:
        return False
    try:
        candidate, verified = put_call.asked(call.ask)
        answer = put_call.read_reply(entry.reply.data, candidate, verified)
    except (ValueError, CouldntCheck):
        # Not swallowed: another GitHub call, or a write's reply that can't be read, isn't a
        # merge, so it's passed over.
        return False
    return answer.answer in put_call.HOLDS_A_COMMIT


def _failed(ask: str, replied: Replied) -> bool | None:
    """The health reply's answer, read strictly against the address its own call asked; None:
    couldn't check. A reply a person gave never counts (rule 16)."""
    if not by_the_module(replied):
        return None
    try:
        host, path = health.asked(ask)
    except ValueError:
        # Not swallowed: an ask the record can't read is couldn't check, by None.
        return None
    answer = health.read_reply(replied.reply.data, host, path).answer
    if answer is Answer.COULDNT_CHECK:
        return None
    return answer is Answer.FAILED
