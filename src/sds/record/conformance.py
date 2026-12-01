"""Check that a record meets the contract the orchestrator states.

It adds entries, and nothing removes them, so it's for a record made to be checked. It doesn't show
that two adds at once are one act: that needs the database, and the record's tests do it.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall, Reply
from sds.orchestrator.entries import Called, ConflictError, Entry, Moved, Replied, StageLine
from sds.orchestrator.record import Record
from sds.record.errors import RefusedReplyError, UnknownKindError
from sds.record.rows import is_same_entry
from sds.record.samples import CLIENT, MODULE, called, every_kind, replied

# What a refused reply says. It's looked for in the refusal.
WORDS = "words of a refused reply"


@dataclass(frozen=True, kw_only=True)
class _Unknown(Moved):
    """A kind the orchestrator doesn't have, though it's made from one that it has."""


def check_record(record: Record, work: str) -> Result:
    """`work` is a name that the record has nothing about."""
    return run_check("the record meets its contract", lambda: _check(record, work))


def _check(record: Record, work: str) -> Found:
    problems: list[str] = []
    for number, point in enumerate(POINTS):
        try:
            problems += point(record, f"{work}, {number}")
        except Exception as error:
            # The error can repeat what an entry holds.
            unchecked = f"{point.__name__.strip('_')}: it raised {type(error).__name__}"
            return Found(number, "points", tuple(problems), (unchecked,))
    return Found(len(POINTS), "points", tuple(problems))


def _no_entries(record: Record, work: str) -> list[str]:
    found = record.entries(work)
    if isinstance(found, Sequence) and len(found) == 0:
        return []
    return ["it doesn't give an empty sequence when there are no entries"]


def _each_kind_comes_back(record: Record, work: str) -> list[str]:
    entries = every_kind(work)
    for number, entry in enumerate(entries, start=1):
        record.add(entry)
        if not _are_same(record.entries(work), entries[:number]):
            return [f"{type(entry).__name__}: what was added isn't what comes back, in its order"]
    return []


def _only_its_own_work(record: Record, work: str) -> list[str]:
    other = f"{work}, other"
    for name in (work, other):
        record.add(every_kind(name)[0])
    if _are_same(record.entries(work), every_kind(work)[:1]):
        return []
    return ["it gives entries about other work"]


def _a_repeat_adds_nothing(record: Record, work: str) -> list[str]:
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
        record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    if _are_same(record.entries(work), entries):
        return []
    return ["a repeat isn't taken as one, or the first entry didn't stay"]


def _a_conflict_raises(record: Record, work: str) -> list[str]:
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
    line = next(entry for entry in entries if type(entry) is StageLine)
    problems = _refused(record, replace(line, line="another"), ConflictError, "a conflict")
    if not _are_same(record.entries(work), entries):
        problems.append("a conflict changed what's kept")
    return problems


def _an_unknown_kind_is_refused(record: Record, work: str) -> list[str]:
    first = every_kind(work)[0]
    unknown = _Unknown(work=work, stage=first.stage, round=1, by=first.by, at=first.at)
    return _refused(record, unknown, UnknownKindError, "an unknown kind")


def _a_reply_to_no_call_is_refused(record: Record, work: str) -> list[str]:
    entry = replied(work, "ask", Reply(CLIENT, WORDS))
    return _refused_reply(record, entry, (), "a reply to no call")


def _a_reply_its_call_refuses_is_refused(record: Record, work: str) -> list[str]:
    call = called(work, PersonCall(name="ask", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT))
    record.add(call)
    entry = replied(work, "ask", Reply(MODULE, WORDS))
    problems = _refused_reply(record, entry, (call,), "a reply from a wrong actor")
    if problems:
        return problems
    entry = replied(work, "ask", Reply(CLIENT, WORDS, acted_on=("app",)))
    return _refused_reply(record, entry, (call,), "a reply its call doesn't allow")


def _refused_reply(
    record: Record, entry: Replied, kept: tuple[Called, ...], what: str
) -> list[str]:
    problems = _refused(record, entry, RefusedReplyError, what)
    if not _are_same(record.entries(entry.work), kept):
        problems.append("it kept a refused reply")
    return problems


def _refused(record: Record, entry: Entry, kind: type[Exception], what: str) -> list[str]:
    try:
        record.add(entry)
    except kind as error:
        return [f"its refusal of {what} repeats it"] if WORDS in str(error) else []
    return [f"{what} isn't refused"]


def _are_same(found: Sequence[Entry], entries: Sequence[Entry]) -> bool:
    return len(found) == len(entries) and all(map(is_same_entry, found, entries))


POINTS: tuple[Callable[[Record, str], list[str]], ...] = (
    _no_entries,
    _each_kind_comes_back,
    _only_its_own_work,
    _a_repeat_adds_nothing,
    _a_conflict_raises,
    _an_unknown_kind_is_refused,
    _a_reply_to_no_call_is_refused,
    _a_reply_its_call_refuses_is_refused,
)
