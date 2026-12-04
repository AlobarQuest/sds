"""Check that a "something happened" door meets `sds.intake.something_happened.SomethingHappened`.

It stores facts and starts work in the records it's given, and nothing removes them, so each is one
made to be checked: the member's record meets `sds.record.member_record.MemberRecord`, and the
work's meets `sds.orchestrator.record.Record`. It gives the door its own kinds of fact and of
change, made up for the check: SDS's code declares no real one here.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from sds.checks.result import Result
from sds.checks.run_check import run_check
from sds.intake.answers import IntakeAnswer, Refusal, Taken
from sds.intake.kinds_of_fact import KindOfFact
from sds.intake.something_happened import ReportedFact, SomethingHappened, facts_work
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.actors import Actor
from sds.orchestrator.entries import Entry, Happened
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.record.conformance import check_points
from sds.record.errors import NotAddedError
from sds.record.member_entries import MemberEntry, MemberName, Reported
from sds.record.member_record import MemberRecord
from sds.record.samples import CLIENT, INSTANCE, MODEL, MODULE, NOON, WARDEN
from sds.record.secret_samples import SECRET_SAMPLES

CHANGE = KindOfChange("made-up change")


def _rule(values: Mapping[str, str]) -> KindOfChange | None:
    """No change when the two values are the same; can't tell when the second isn't a version."""
    if values["to"] == values["from"]:
        return None
    if values["to"] == "not a version":
        raise ValueError(values["to"])
    return CHANGE


FACT = KindOfFact("made-up fact", ("from", "to"), _rule)
FACTS = Declared("kind of fact", [FACT])
CHANGES = Declared("kind of change", [CHANGE])


@dataclass(frozen=True)
class _Given:
    door: SomethingHappened
    record: MemberRecord
    works: Record

    def send(self, members: object, reported: object, works: Record | None = None) -> object:
        """The door's answer, with the made-up kinds, on the work's record or on `works`."""
        on = self.works if works is None else works
        return self.door(self.record, on, members, FACTS, CHANGES, reported)


class _Unreached:
    """A record whose database gives no answer."""

    def entries(self, member: MemberName) -> tuple[MemberEntry, ...]:
        raise NotAddedError("the database gave no answer")

    def add(self, entry: MemberEntry) -> None:
        raise NotAddedError("the database gave no answer")


@dataclass
class _FailsOnce:
    """The work's record, but its first add gives no answer."""

    works: Record
    failed: bool = False

    def entries(self, work: str) -> Sequence[Entry]:
        return self.works.entries(work)

    def add(self, entry: Entry) -> None:
        if not self.failed:
            self.failed = True
            raise NotAddedError("the database gave no answer")
        self.works.add(entry)


def check_something_happened(
    door: SomethingHappened, record: MemberRecord, works: Record, client: Client
) -> Result:
    """`client` is one neither record has anything about. Each point names a member of its own."""
    return run_check(
        "the something-happened door meets its contract",
        lambda: check_points(
            POINTS,
            _Given(door, record, works),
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
        member=fact.member,
        fact=fact.fact,
        happened=fact.happened,
        by=fact.by,
        at=fact.at,
        kind=fact.kind,
        values=fact.values,
    )


def _listed(member: Member) -> Portfolio:
    return Portfolio(member.client, [member])


def _is(
    answer: object, taken: Taken, refusal: Refusal | None = None, work: str | None = None
) -> bool:
    if not isinstance(answer, IntakeAnswer):
        return False
    return answer.taken is taken and answer.refusal is refusal and answer.work == work


def _kept_only(given: _Given, member: Member, *facts: ReportedFact) -> list[str]:
    if given.record.entries(MemberName.of(member)) == tuple(_entry(fact) for fact in facts):
        return []
    return ["the record doesn't hold only what was stored"]


def _a_fact_is_stored(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    if not _is(given.send(_listed(member), fact), Taken.STORED):
        return ["a whole fact about a listed member isn't stored"]
    return _kept_only(given, member, fact)


def _a_repeat_is_stored_once(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    for _ in range(2):
        if not _is(given.send(_listed(member), fact), Taken.STORED):
            return ["a fact sent again isn't stored"]
    return _kept_only(given, member, fact)


def _a_conflict_is_refused(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    given.send(_listed(member), fact)
    for other in (replace(fact, happened="a backup failed"), replace(fact, by=WARDEN)):
        answer = given.send(_listed(member), other)
        if not _is(answer, Taken.REFUSED, Refusal.A_CONFLICT):
            return ["another fact under a stored name isn't refused as a conflict"]
    return _kept_only(given, member, fact)


def _another_member_is_refused(given: _Given, member: Member) -> list[str]:
    others = Portfolio(member.client, [replace(member, name=f"{member.name}, other")])
    answer = given.send(others, _fact(member))
    if not _is(answer, Taken.REFUSED, Refusal.NOT_A_MEMBER):
        return ["a fact about a member that isn't listed isn't refused"]
    return _kept_only(given, member)


def _unread_members_couldnt_check(given: _Given, member: Member) -> list[str]:
    for members in (Unread("the list timed out"), None):
        if not _is(given.send(members, _fact(member)), Taken.COULDNT_CHECK):
            return ["members that aren't read whole don't give couldn't check"]
    return _kept_only(given, member)


def _an_unreached_record_couldnt_check(given: _Given, member: Member) -> list[str]:
    door, works = given.door, given.works
    answer = door(_Unreached(), works, _listed(member), FACTS, CHANGES, _fact(member))
    if not _is(answer, Taken.COULDNT_CHECK):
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
        answer = given.send(_listed(member), each)
        if not _is(answer, Taken.REFUSED, Refusal.NOT_WHOLE):
            return ["a field of the wrong type, or blank, isn't refused"]
    return _kept_only(given, member)


def _a_secret_is_refused(given: _Given, member: Member) -> list[str]:
    fact = _fact(member)
    problems = []
    for kind, value in SECRET_SAMPLES:
        for each in (replace(fact, happened=value), replace(fact, by=replace(MODULE, name=value))):
            answer = given.send(_listed(member), each)
            if not _is(answer, Taken.REFUSED, Refusal.A_SECRET):
                problems.append(f"a {kind}'s shape isn't refused")
            elif value in repr(answer):
                problems.append(f"the answer repeats a {kind}'s shape")
    return list(dict.fromkeys(problems)) + _kept_only(given, member)


def _of_a_kind(member: Member, to: str = "2.0", by: Actor = MODULE) -> ReportedFact:
    """A fact of the made-up kind, its values given out of their names' order."""
    return replace(
        _fact(member),
        fact="dependency update 8",
        by=by,
        kind=FACT.name,
        values=(("to", to), ("from", "1.9")),
    )


def _first(fact: ReportedFact) -> Happened:
    return Happened(
        work=facts_work(fact.member, fact.fact),
        stage=Stage.INTAKE,
        round=1,
        by=fact.by,
        at=fact.at,
        client=fact.member.client,
        member=fact.member.name,
        fact=fact.fact,
        kind=CHANGE.name,
    )


def _works_only(given: _Given, fact: ReportedFact, *first: Happened) -> list[str]:
    if given.works.entries(facts_work(fact.member, fact.fact)) == first:
        return []
    return ["the work's record doesn't hold only the work's first entry, or holds a work"]


def _a_fact_of_a_kind_starts_one_work(given: _Given, member: Member) -> list[str]:
    fact = _of_a_kind(member)
    work = facts_work(fact.member, fact.fact)
    for _ in range(2):
        if not _is(given.send(_listed(member), fact), Taken.STORED, work=work):
            return ["a fact whose rule gives a kind of change doesn't start its work, named"]
    return _kept_only(given, member, fact) + _works_only(given, fact, _first(fact))


def _a_fact_whose_rule_gives_none_starts_none(given: _Given, member: Member) -> list[str]:
    fact = _of_a_kind(member, to="1.9")
    if not _is(given.send(_listed(member), fact), Taken.STORED):
        return ["a fact whose rule gives none isn't stored, or starts work"]
    return _kept_only(given, member, fact) + _works_only(given, fact)


def _a_rule_that_cant_tell_stores_nothing(given: _Given, member: Member) -> list[str]:
    fact = _of_a_kind(member, to="not a version")
    answer = given.send(_listed(member), fact)
    if not _is(answer, Taken.COULDNT_CHECK):
        return ["a rule that can't tell doesn't give couldn't check"]
    if "not a version" in repr(answer):
        return ["the answer repeats what the rule's error held"]
    return _kept_only(given, member) + _works_only(given, fact)


def _a_retry_starts_the_work_a_failed_add_left(given: _Given, member: Member) -> list[str]:
    fact = _of_a_kind(member)
    work = facts_work(fact.member, fact.fact)
    if _is(given.send(_listed(member), fact, _FailsOnce(given.works)), Taken.STORED, work=work):
        return ["a work that wasn't added is said to be started"]
    if not _is(given.send(_listed(member), fact), Taken.STORED, work=work):
        return ["a fact sent again doesn't start the work a failed add left"]
    return _kept_only(given, member, fact) + _works_only(given, fact, _first(fact))


def _a_fact_of_a_kind_by_anyone_but_a_module_is_refused(given: _Given, member: Member) -> list[str]:
    for by in (MODEL, CLIENT, WARDEN, INSTANCE):
        answer = given.send(_listed(member), _of_a_kind(member, by=by))
        if not _is(answer, Taken.REFUSED, Refusal.NOT_BY_A_MODULE):
            return [f"a fact with a kind by {by.kind.value} isn't refused"]
    return _kept_only(given, member) + _works_only(given, _of_a_kind(member))


def _a_kind_or_values_not_declared_are_refused(given: _Given, member: Member) -> list[str]:
    fact = _of_a_kind(member)
    wrong = (
        (replace(fact, kind="another made-up fact"), Refusal.NOT_A_KIND),
        (replace(fact, values=fact.values[:1]), Refusal.NOT_ITS_VALUES),
        (replace(fact, values=(*fact.values, ("more", "1"))), Refusal.NOT_ITS_VALUES),
        (replace(fact, values=(*fact.values, ("to", "2.1"))), Refusal.NOT_ITS_VALUES),
    )
    for each, refusal in wrong:
        if not _is(given.send(_listed(member), each), Taken.REFUSED, refusal):
            return ["a kind that isn't declared, or values that aren't its kind's, aren't refused"]
    return _kept_only(given, member) + _works_only(given, fact)


POINTS: tuple[Callable[[_Given, Member], list[str]], ...] = (
    _a_fact_is_stored,
    _a_repeat_is_stored_once,
    _a_conflict_is_refused,
    _another_member_is_refused,
    _unread_members_couldnt_check,
    _an_unreached_record_couldnt_check,
    _a_wrong_field_is_refused,
    _a_secret_is_refused,
    _a_fact_of_a_kind_starts_one_work,
    _a_fact_whose_rule_gives_none_starts_none,
    _a_rule_that_cant_tell_stores_nothing,
    _a_retry_starts_the_work_a_failed_add_left,
    _a_fact_of_a_kind_by_anyone_but_a_module_is_refused,
    _a_kind_or_values_not_declared_are_refused,
)
