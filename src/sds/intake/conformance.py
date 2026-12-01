"""Check that a "something happened" door meets `sds.intake.something_happened.SomethingHappened`.

It stores facts in the record it's given, and nothing removes them, so that record is one made to be
checked, and it meets `sds.record.member_record.MemberRecord`.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from sds.checks.result import Result
from sds.checks.run_check import run_check
from sds.intake.answers import IntakeAnswer, Refusal, Taken
from sds.intake.something_happened import ReportedFact, SomethingHappened
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.record.conformance import check_points
from sds.record.errors import NotAddedError
from sds.record.member_entries import MemberEntry, MemberName, Reported
from sds.record.member_record import MemberRecord
from sds.record.samples import MODULE, NOON, WARDEN
from sds.record.secret_samples import SECRET_SAMPLES


@dataclass(frozen=True)
class _Given:
    door: SomethingHappened
    record: MemberRecord


class _Unreached:
    """A record whose database gives no answer."""

    def entries(self, member: MemberName) -> tuple[MemberEntry, ...]:
        raise NotAddedError("the database gave no answer")

    def add(self, entry: MemberEntry) -> None:
        raise NotAddedError("the database gave no answer")


def check_something_happened(
    door: SomethingHappened, record: MemberRecord, client: Client
) -> Result:
    """`client` is one the record has nothing about. Each point names a member of its own."""
    return run_check(
        "the something-happened door meets its contract",
        lambda: check_points(
            POINTS,
            _Given(door, record),
            lambda number: Member(name=f"member-check, {number}", client=client),
        ),
    )


def _fact(member: Member) -> ReportedFact:
    return ReportedFact(
        member=MemberName.of(member),
        fact="backup 2026-01-01",
        happened="a backup ran",
        by=MODULE,
        at=NOON,
    )


def _entry(fact: ReportedFact) -> Reported:
    return Reported(
        member=fact.member, fact=fact.fact, happened=fact.happened, by=fact.by, at=fact.at
    )


def _listed(member: Member) -> Portfolio:
    return Portfolio(member.client, [member])


def _is(answer: object, taken: Taken, refusal: Refusal | None = None) -> bool:
    if not isinstance(answer, IntakeAnswer):
        return False
    return answer.taken is taken and answer.refusal is refusal


def _kept_only(given: _Given, member: Member, *facts: ReportedFact) -> list[str]:
    if given.record.entries(MemberName.of(member)) == tuple(_entry(fact) for fact in facts):
        return []
    return ["the record doesn't hold only what was stored"]


def _a_fact_is_stored(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    if not _is(given.door(given.record, _listed(member), fact), Taken.STORED):
        return ["a whole fact about a listed member isn't stored"]
    return _kept_only(given, member, fact)


def _a_repeat_is_stored_once(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    for _ in range(2):
        if not _is(given.door(given.record, _listed(member), fact), Taken.STORED):
            return ["a fact sent again isn't stored"]
    return _kept_only(given, member, fact)


def _a_conflict_is_refused(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    given.door(given.record, _listed(member), fact)
    for other in (replace(fact, happened="a backup failed"), replace(fact, by=WARDEN)):
        answer = given.door(given.record, _listed(member), other)
        if not _is(answer, Taken.REFUSED, Refusal.A_CONFLICT):
            return ["another fact under a stored name isn't refused as a conflict"]
    return _kept_only(given, member, fact)


def _another_member_is_refused(given: _Given, member: Member) -> list[str]:
    others = Portfolio(member.client, [replace(member, name=f"{member.name}, other")])
    answer = given.door(given.record, others, _fact(member))
    if not _is(answer, Taken.REFUSED, Refusal.NOT_A_MEMBER):
        return ["a fact about a member that isn't listed isn't refused"]
    return _kept_only(given, member)


def _unread_members_couldnt_check(given: _Given, member: Member) -> list[str]:
    for members in (Unread("the list timed out"), None):
        if not _is(given.door(given.record, members, _fact(member)), Taken.COULDNT_CHECK):
            return ["members that aren't read whole don't give couldn't check"]
    return _kept_only(given, member)


def _an_unreached_record_couldnt_check(given: _Given, member: Member) -> list[str]:
    if not _is(given.door(_Unreached(), _listed(member), _fact(member)), Taken.COULDNT_CHECK):
        return ["a record that gives no answer doesn't give couldn't check"]
    return []


def _a_wrong_field_is_refused(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    wrong = (
        replace(fact, fact=" "),
        replace(fact, happened=""),
        replace(fact, fact=7),
        replace(fact, by="a module"),
        replace(fact, at=NOON.replace(tzinfo=None)),
        replace(fact, member="member-1"),
        "a backup ran",
    )
    for each in wrong:
        answer = given.door(given.record, _listed(member), each)
        if not _is(answer, Taken.REFUSED, Refusal.NOT_WHOLE):
            return ["a field of the wrong type, or blank, isn't refused"]
    return _kept_only(given, member)


def _a_secret_is_refused(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    problems = []
    for kind, value in SECRET_SAMPLES:
        for each in (replace(fact, happened=value), replace(fact, by=replace(MODULE, name=value))):
            answer = given.door(given.record, _listed(member), each)
            if not _is(answer, Taken.REFUSED, Refusal.A_SECRET):
                problems.append(f"a {kind}'s shape isn't refused")
            elif value in repr(answer):
                problems.append(f"the answer repeats a {kind}'s shape")
    return list(dict.fromkeys(problems)) + _kept_only(given, member)


POINTS: tuple[Callable[[_Given, Member], list[str]], ...] = (
    _a_fact_is_stored,
    _a_repeat_is_stored_once,
    _a_conflict_is_refused,
    _another_member_is_refused,
    _unread_members_couldnt_check,
    _an_unreached_record_couldnt_check,
    _a_wrong_field_is_refused,
    _a_secret_is_refused,
)
