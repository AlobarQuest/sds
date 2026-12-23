"""Check that a record meets the contract the orchestrator states.

It adds entries, and nothing removes them, so it's for a record made to be checked. It doesn't show
that two adds at once are one act: that needs the database, and the record's tests do it.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any, Protocol

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.checks.secret_shapes import SECRET_SHAPES
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModuleCall, PersonCall, Reply
from sds.orchestrator.entries import (
    Called,
    Cancelled,
    Closed,
    ConflictError,
    Entry,
    Held,
    Lifted,
    Moved,
    Replied,
    Retried,
    StageLine,
    Stopped,
    Stuck,
)
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.record.errors import (
    RefusedCancelledError,
    RefusedReplyError,
    RefusedRetriedError,
    RefusedStuckError,
    SecretInEntryError,
    UnknownKindError,
)
from sds.record.member_entries import MemberEntry
from sds.record.rows import is_same_entry
from sds.record.samples import (
    BEFORE,
    CLIENT,
    INSTANCE,
    MODULE,
    NOON,
    WARDEN,
    called,
    every_kind,
    replied,
)
from sds.record.secret_samples import SECRET_SAMPLES

# The kinds a refusal for a secret's shape may name.
KNOWN_KINDS = frozenset(kind for kind, _ in SECRET_SHAPES)

# What a refused reply says. It's looked for in the refusal.
WORDS = "words of a refused reply"


class Adds(Protocol):
    """A record of either kind, as the shared points use it."""

    def add(self, entry: Any, /) -> None: ...


@dataclass(frozen=True, kw_only=True)
class _Unknown(Moved):
    """A kind the orchestrator doesn't have, though it's made from one that it has."""


def check_record(record: Record, work: str) -> Result:
    """`work` is a name that the record has nothing about."""
    return run_check(
        "the record meets its contract",
        lambda: check_points(POINTS, record, lambda number: f"{work}, {number}"),
    )


def check_points[R, N](
    points: Sequence[Callable[[R, N], list[str]]], record: R, name: Callable[[int], N]
) -> Found:
    """Each point is given a name of its own that the record has nothing about."""
    problems: list[str] = []
    for number, point in enumerate(points):
        try:
            problems += point(record, name(number))
        except Exception as error:
            # The error can repeat what an entry holds.
            unchecked = f"{point.__name__.strip('_')}: it raised {type(error).__name__}"
            return Found(number, "points", tuple(problems), (unchecked,))
    return Found(len(points), "points", tuple(problems))


def _no_entries(record: Record, work: str) -> list[str]:
    found = record.entries(work)
    if isinstance(found, Sequence) and len(found) == 0:
        return []
    return ["it doesn't give an empty sequence when there are no entries"]


def _each_kind_comes_back(record: Record, work: str) -> list[str]:
    entries = every_kind(work)
    for number, entry in enumerate(entries, start=1):
        record.add(entry)
        if not are_same(record.entries(work), entries[:number]):
            return [f"{type(entry).__name__}: what was added isn't what comes back, in its order"]
    return []


def _only_its_own_work(record: Record, work: str) -> list[str]:
    other = f"{work}, other"
    for name in (work, other):
        record.add(every_kind(name)[0])
    if are_same(record.entries(work), every_kind(work)[:1]):
        return []
    return ["it gives entries about other work"]


def _a_repeat_adds_nothing(record: Record, work: str) -> list[str]:
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
        record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    if are_same(record.entries(work), entries):
        return []
    return ["a repeat isn't taken as one, or the first entry didn't stay"]


def _a_conflict_raises(record: Record, work: str) -> list[str]:
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
    line = next(entry for entry in entries if type(entry) is StageLine)
    problems = refused(record, replace(line, line="another"), ConflictError, "a conflict")
    if not are_same(record.entries(work), entries):
        problems.append("a conflict changed what's kept")
    return problems


def _an_unknown_kind_is_refused(record: Record, work: str) -> list[str]:
    first = every_kind(work)[0]
    unknown = _Unknown(work=work, stage=first.stage, round=1, by=first.by, at=first.at)
    return refused(record, unknown, UnknownKindError, "an unknown kind")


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


def _a_stuck_naming_no_reply_is_refused(record: Record, work: str) -> list[str]:
    """A reply of its call name is kept, at Make, so a record that matches on the name alone takes
    it."""
    call = PersonCall(name=WORDS, ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)
    kept = (called(work, call), replied(work, WORDS, Reply(CLIENT, "yes")))
    for entry in kept:
        record.add(entry)
    stuck = Stuck(work=work, stage=Stage.RELEASE, round=1, by=INSTANCE, at=NOON, call_name=WORDS)
    problems = refused(record, stuck, RefusedStuckError, "a stuck entry that names no reply")
    if not are_same(record.entries(work), kept):
        problems.append("it kept a refused stuck entry")
    return problems


def _a_retry_naming_nothing_in_its_place_is_refused(record: Record, work: str) -> list[str]:
    """A reply and a stuck entry of its call name are kept, at Release in another round, so a
    record that matches on the name alone takes it."""
    call = ModuleCall(name=WORDS, ask="?", module="module-1")
    at_release = {"stage": Stage.RELEASE, "round": 1}
    kept = (
        replace(called(work, call), **at_release),
        replace(replied(work, WORDS, Reply(MODULE, "no")), **at_release),
        Stuck(work=work, **at_release, by=INSTANCE, at=NOON, call_name=WORDS),
    )
    for entry in kept:
        record.add(entry)
    retried = Retried(work=work, stage=Stage.RELEASE, round=2, by=WARDEN, at=NOON, call_name=WORDS)
    problems = refused(
        record,
        retried,
        RefusedRetriedError,
        "a retry that names neither a stuck entry nor a reply at Release in its place",
    )
    if not are_same(record.entries(work), kept):
        problems.append("it kept a refused retry")
    return problems


def _a_retry_naming_a_reply_at_release_is_taken(record: Record, work: str) -> list[str]:
    """No stuck entry is kept, so a record that takes a retry only of a stuck entry refuses it."""
    call = ModuleCall(name=WORDS, ask="?", module="module-1")
    at_release = {"stage": Stage.RELEASE, "round": 1}
    kept = (
        replace(called(work, call), **at_release),
        replace(replied(work, WORDS, Reply(MODULE, "no")), **at_release),
    )
    for entry in kept:
        record.add(entry)
    retried = Retried(work=work, **at_release, by=WARDEN, at=NOON, call_name=WORDS)
    try:
        record.add(retried)
    except RefusedRetriedError:
        # Not swallowed: the refusal is this point's problem, named without its text.
        return ["a retry that names a reply at Release isn't taken"]
    if not are_same(record.entries(work), (*kept, retried)):
        return ["a retry that names a reply at Release isn't kept"]
    return []


def _a_retry_at_watch_and_report_naming_no_stop_in_its_place_is_refused(
    record: Record, work: str
) -> list[str]:
    """D-153: a reply of its name is kept at Watch and report in its round, and a stop of its name
    there in another round, so a record that takes a retry of any kind of its name, or of a stop
    anywhere, takes it. Whether a retry naming a kept stop is taken is `_each_kind_comes_back`'s."""
    call = ModuleCall(name="2", ask="?", module="module-1")
    at_watch = {"stage": Stage.WATCH_AND_REPORT, "round": 1}
    kept = (
        replace(called(work, call), **at_watch),
        replace(replied(work, call.name, Reply(MODULE, "no")), **at_watch),
        Stopped(
            work=work,
            stage=Stage.WATCH_AND_REPORT,
            round=2,
            by=INSTANCE,
            at=NOON,
            reason="a stop",
            number=2,
        ),
    )
    for entry in kept:
        record.add(entry)
    retried = Retried(work=work, **at_watch, by=WARDEN, at=NOON, call_name=call.name)
    problems = refused(
        record,
        retried,
        RefusedRetriedError,
        "a retry at Watch and report that names no stop in its place",
    )
    if not are_same(record.entries(work), kept):
        problems.append("it kept a refused retry")
    return problems


def _a_stuck_at_watch_and_report_naming_no_reply_in_its_place_is_refused(
    record: Record, work: str
) -> list[str]:
    """D-158: a reply of its call name is kept at Release in its round, and at Watch and report in
    another round, so a record that matches the name at any stage, or in any round, takes it."""
    kept = (
        *_a_call_and_its_reply(work, WORDS, stage=Stage.RELEASE, round=1),
        *_a_call_and_its_reply(work, WORDS, **_at_watch(2)),
    )
    for entry in kept:
        record.add(entry)
    stuck = Stuck(work=work, **_at_watch(1), by=INSTANCE, at=NOON, call_name=WORDS)
    problems = refused(
        record,
        stuck,
        RefusedStuckError,
        "a stuck entry at Watch and report that names no reply in its place",
    )
    if not are_same(record.entries(work), kept):
        problems.append("it kept a refused stuck entry at Watch and report")
    return problems


def _a_retry_of_a_stuck_entry_at_watch_and_report_is_taken(record: Record, work: str) -> list[str]:
    """D-158: the stuck entry's call name, "1", is a number but not a stop's name, so a record that
    reads every number at Watch and report as a stop's name refuses the retry."""
    name = "1"
    kept = (
        *_a_call_and_its_reply(work, name, **_at_watch(1)),
        Stuck(work=work, **_at_watch(1), by=INSTANCE, at=NOON, call_name=name),
    )
    retried = Retried(work=work, **_at_watch(1), by=WARDEN, at=NOON, call_name=name)
    try:
        for entry in (*kept, retried):
            record.add(entry)
    except RefusedRetriedError:
        # Not swallowed: the refusal is this point's problem, named without its text.
        return ["a retry that names a stuck entry at Watch and report isn't taken"]
    if not are_same(record.entries(work), (*kept, retried)):
        return ["a retry that names a stuck entry at Watch and report isn't kept"]
    return []


def _a_stuck_at_make_naming_no_reply_in_its_place_is_refused(
    record: Record, work: str
) -> list[str]:
    """D-165: a reply of its call name is kept at Release in its round, and at Make in another
    round, so a record that matches the name at any stage, or in any round, takes it."""
    kept = (
        *_a_call_and_its_reply(work, WORDS, stage=Stage.RELEASE, round=1),
        *_a_call_and_its_reply(work, WORDS, **_at_make(2)),
    )
    for entry in kept:
        record.add(entry)
    stuck = Stuck(work=work, **_at_make(1), by=INSTANCE, at=NOON, call_name=WORDS)
    problems = refused(
        record, stuck, RefusedStuckError, "a stuck entry at Make that names no reply in its place"
    )
    if not are_same(record.entries(work), kept):
        problems.append("it kept a refused stuck entry at Make")
    return problems


def _a_retry_of_a_stuck_entry_at_make_is_taken(record: Record, work: str) -> list[str]:
    """D-165: the stuck entry's call name, "2", is a stop's name at Watch and report, and a retry at
    Make never names a stop, so a record that reads it as a stop's name at every stage refuses the
    retry, and so does one that takes no stuck entry at Make."""
    name = "2"
    kept = (
        *_a_call_and_its_reply(work, name, **_at_make(1)),
        Stuck(work=work, **_at_make(1), by=INSTANCE, at=NOON, call_name=name),
    )
    retried = Retried(work=work, **_at_make(1), by=WARDEN, at=NOON, call_name=name)
    try:
        for entry in (*kept, retried):
            record.add(entry)
    except (RefusedStuckError, RefusedRetriedError):
        # Not swallowed: the refusal is this point's problem, named without its text.
        return ["a retry that names a stuck entry at Make isn't taken"]
    if not are_same(record.entries(work), (*kept, retried)):
        return ["a retry that names a stuck entry at Make isn't kept"]
    return []


def _at_make(round: int) -> dict[str, Any]:
    return {"stage": Stage.MAKE, "round": round}


def _a_call_and_its_reply(work: str, name: str, **place: Any) -> tuple[Entry, ...]:
    call = ModuleCall(name=name, ask="?", module="module-1")
    return (
        replace(called(work, call), **place),
        replace(replied(work, name, Reply(MODULE, "no")), **place),
    )


def _a_cancel_at_watch_and_report_of_work_not_held_is_refused(
    record: Record, work: str
) -> list[str]:
    """D-156: a hold is kept in its round, with the Warden's lift there, and another hold in another
    round, so a record that takes a cancel of work held in any round, or held but lifted, takes it.
    Its account holds `WORDS`, which the refusal mustn't repeat."""
    kept = (_held(work, 1), _lifted(work, 1), _held(work, 2))
    for entry in kept:
        record.add(entry)
    cancelled = replace(_cancelled_from_the_hold(work, 1), account=WORDS)
    problems = refused(
        record, cancelled, RefusedCancelledError, "a cancel at Watch and report of work not held"
    )
    if not are_same(record.entries(work), kept):
        problems.append("it kept a refused cancel")
    return problems


def _a_cancel_from_the_hold_is_taken(record: Record, work: str) -> list[str]:
    """D-156: held work, not lifted, so a record that takes no cancel at Watch and report refuses
    it."""
    kept = (_held(work, 1),)
    cancelled = _cancelled_from_the_hold(work, 1)
    for entry in kept:
        record.add(entry)
    try:
        record.add(cancelled)
    except RefusedCancelledError:
        # Not swallowed: the refusal is this point's problem, named without its text.
        return ["a cancel from the hold isn't taken"]
    if not are_same(record.entries(work), (*kept, cancelled)):
        return ["a cancel from the hold isn't kept"]
    return []


def _held(work: str, round: int) -> Held:
    return Held(work=work, **_at_watch(round), by=INSTANCE, at=NOON, commit=BEFORE)


def _lifted(work: str, round: int) -> Lifted:
    return Lifted(work=work, **_at_watch(round), by=WARDEN, at=NOON)


def _cancelled_from_the_hold(work: str, round: int) -> Cancelled:
    return Cancelled(work=work, **_at_watch(round), by=CLIENT, at=NOON)


def _at_watch(round: int) -> dict[str, Any]:
    return {"stage": Stage.WATCH_AND_REPORT, "round": round}


def _a_first_and_a_second_close_at_one_place_are_kept(record: Record, work: str) -> list[str]:
    """D-153: a close at Watch and report, then the Warden's second close there, which has its own
    name, so a record that keys a close without its name takes it as a conflict."""
    second = _closed_again_for(work, 1, "Watch and report had no reply yet")
    kept = (replace(second, ends_stop=None), second)
    try:
        for entry in kept:
            record.add(entry)
    except ConflictError:
        # Not swallowed: the conflict is this point's problem, named without its text.
        return ["a second close is taken as a conflict with the first close at its place"]
    if not are_same(record.entries(work), kept):
        return ["a first and a second close at one place aren't both kept, in their order"]
    return []


def _a_secret_is_refused(record: Record, work: str) -> list[str]:
    """A secret's shape of each kind, one in each kind of entry, its work holding it, and one only
    in what a close says was done."""
    added = [
        (_stopped_for(work, round, value), value)
        for round, (_, value) in enumerate(SECRET_SAMPLES, start=1)
    ]
    _, value = SECRET_SAMPLES[0]
    added += [(entry, value) for entry in every_kind(f"{work} {value}")]
    added += [(_closed_for(work, len(added), value), value)]
    added += [(_closed_again_for(work, len(added), value), value)]
    problems = [problem for entry, value in added for problem in screened(record, entry, value)]
    if any(record.entries(name) for name in {entry.work for entry, _ in added}):
        problems.append("it kept an entry that holds a secret's shape")
    return problems


def _stopped_for(work: str, round: int, value: str) -> Stopped:
    """Numbered by its round, so the first is a stop's first and the rest are later stops."""
    return Stopped(
        work=work, stage=Stage.MAKE, round=round, by=INSTANCE, at=NOON, reason=value, number=round
    )


def _closed_for(work: str, round: int, value: str) -> Closed:
    """A secret's shape only in what the close says was done (D-151)."""
    return Closed(work=work, stage=Stage.MAKE, round=round, by=WARDEN, at=NOON, account=value)


def _closed_again_for(work: str, round: int, value: str) -> Closed:
    """A secret's shape only in the account the second close holds (D-153)."""
    return Closed(
        work=work,
        stage=Stage.WATCH_AND_REPORT,
        round=round,
        by=WARDEN,
        at=NOON,
        account=value,
        ends_stop=1,
    )


def screened(record: Adds, entry: Entry | MemberEntry, value: str) -> list[str]:
    """The screen comes before every other check, so an entry the record refuses for another reason
    wasn't screened: a retry, say, whose stop the screen refused before it."""
    try:
        record.add(entry)
    except (RefusedReplyError, RefusedStuckError, RefusedRetriedError) as other:
        # Not swallowed: the refusal is this point's problem, named by its type, not its text.
        kind = type(entry).__name__
        return [f"a secret's shape in a {kind} isn't refused: it raised {type(other).__name__}"]
    except SecretInEntryError as error:
        problems = ["its refusal of a secret's shape repeats it"] if holds(error, value) else []
        if not error.kinds:
            problems.append("its refusal of a secret's shape names no kind")
        if not set(error.kinds) <= KNOWN_KINDS:
            problems.append("its refusal of a secret's shape names a kind it doesn't know")
        return problems
    return [f"a secret's shape in a {type(entry).__name__} isn't refused"]


def _refused_reply(
    record: Record, entry: Replied, kept: tuple[Called, ...], what: str
) -> list[str]:
    problems = refused(record, entry, RefusedReplyError, what)
    if not are_same(record.entries(entry.work), kept):
        problems.append("it kept a refused reply")
    return problems


def refused(
    record: Adds, entry: Entry | MemberEntry, kind: type[Exception], what: str
) -> list[str]:
    """A refusal that repeats `WORDS` repeats what the entry holds."""
    try:
        record.add(entry)
    except kind as error:
        return [f"its refusal of {what} repeats it"] if holds(error, WORDS) else []
    return [f"{what} isn't refused"]


def holds(error: BaseException, text: str) -> bool:
    """Whether a refusal holds `text` anywhere it keeps data: its arguments, any attribute
    (`kinds` included), inside any tuple, list, set, or dict it keeps, or in an exception it was
    raised from. A refusal travels into logs and reasons, so keeping the refused entry, or any
    part of it, on the refusal is itself a repeat. The probe reads only whether the text is
    there, never what it means."""
    return any(text in part for part in _texts_in(error, set()))


def _texts_in(value: object, seen: set[int]) -> Iterator[str]:
    if id(value) in seen:
        return
    seen.add(id(value))
    if isinstance(value, BaseException):
        for part in (*value.args, *vars(value).values(), value.__cause__, value.__context__):
            if part is not None:
                yield from _texts_in(part, seen)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _texts_in(key, seen)
            yield from _texts_in(item, seen)
    elif isinstance(value, tuple | list | set | frozenset):
        for item in value:
            yield from _texts_in(item, seen)
    else:
        yield str(value)


def are_same(found: Sequence[Entry | MemberEntry], entries: Sequence[Entry | MemberEntry]) -> bool:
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
    _a_stuck_naming_no_reply_is_refused,
    _a_retry_naming_nothing_in_its_place_is_refused,
    _a_retry_naming_a_reply_at_release_is_taken,
    _a_retry_at_watch_and_report_naming_no_stop_in_its_place_is_refused,
    _a_stuck_at_watch_and_report_naming_no_reply_in_its_place_is_refused,
    _a_retry_of_a_stuck_entry_at_watch_and_report_is_taken,
    _a_stuck_at_make_naming_no_reply_in_its_place_is_refused,
    _a_retry_of_a_stuck_entry_at_make_is_taken,
    _a_first_and_a_second_close_at_one_place_are_kept,
    _a_cancel_at_watch_and_report_of_work_not_held_is_refused,
    _a_cancel_from_the_hold_is_taken,
    _a_secret_is_refused,
)
