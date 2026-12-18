"""Check that a record of entries about a member meets `sds.record.member_record.MemberRecord`.

It adds entries, and nothing removes them, so it's for a record made to be checked. It doesn't show
that two adds at once are one act: that needs the database, and the record's tests do it.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta

from sds.checks.result import Result
from sds.checks.run_check import run_check
from sds.orchestrator.entries import ConflictError
from sds.record.conformance import WORDS, are_same, check_points, refused, screened
from sds.record.errors import RefusedOnboardingError, UnknownKindError
from sds.record.member_entries import MemberName, Reported
from sds.record.member_record import MemberRecord
from sds.record.samples import about_member, onboarded, onboarding_approved, reported_about
from sds.record.secret_samples import SECRET_SAMPLES


@dataclass(frozen=True, kw_only=True)
class _Unknown(Reported):
    """A kind the record doesn't have, though it's made from one that it has."""


def check_member_record(record: MemberRecord, member: MemberName) -> Result:
    """`member` is a member that the record has nothing about. Each point names one of its own."""
    return run_check(
        "the member record meets its contract",
        lambda: check_points(POINTS, record, lambda number: _numbered(member, number)),
    )


def _numbered(member: MemberName, number: int) -> MemberName:
    return replace(member, name=f"{member.name}, {number}")


def _no_entries(record: MemberRecord, member: MemberName) -> list[str]:
    found = record.entries(member)
    if isinstance(found, Sequence) and len(found) == 0:
        return []
    return ["it doesn't give an empty sequence when there are no entries"]


def _each_comes_back(record: MemberRecord, member: MemberName) -> list[str]:
    entries = about_member(member)
    for number, entry in enumerate(entries, start=1):
        record.add(entry)
        if not are_same(record.entries(member), entries[:number]):
            return [f"{entry.name}: what was added isn't what comes back, in its order"]
    return []


def _only_its_own_member(record: MemberRecord, member: MemberName) -> list[str]:
    """The same member's name under another client is another member."""
    others = (
        replace(member, client=f"{member.client}, other"),
        replace(member, name=f"{member.name}, other"),
    )
    for name in (member, *others):
        record.add(about_member(name)[0])
    if are_same(record.entries(member), about_member(member)[:1]):
        return []
    return ["it gives entries about other members"]


def _a_repeat_adds_nothing(record: MemberRecord, member: MemberName) -> list[str]:
    entries = about_member(member)
    for entry in entries:
        record.add(entry)
        record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    if are_same(record.entries(member), entries):
        return []
    return ["a repeat isn't taken as one, or the first entry didn't stay"]


def _a_conflict_raises(record: MemberRecord, member: MemberName) -> list[str]:
    entries = about_member(member)
    for entry in entries:
        record.add(entry)
    other = replace(reported_about(member)[0], happened=WORDS)
    problems = refused(record, other, ConflictError, "a conflict")
    if not are_same(record.entries(member), entries):
        problems.append("a conflict changed what's kept")
    return problems


def _an_unknown_kind_is_refused(record: MemberRecord, member: MemberName) -> list[str]:
    first = reported_about(member)[0]
    unknown = _Unknown(member=member, fact=first.fact, happened=WORDS, by=first.by, at=first.at)
    return refused(record, unknown, UnknownKindError, "an unknown kind")


def _a_secret_is_refused(record: MemberRecord, member: MemberName) -> list[str]:
    """A secret's shape of each kind, and one in each of an entry's texts, its member holding it."""
    first = reported_about(member)[0]
    added = [
        (replace(first, fact=f"{first.fact}, {number}", happened=value), value)
        for number, (_, value) in enumerate(SECRET_SAMPLES)
    ]
    _, value = SECRET_SAMPLES[0]
    held = replace(member, client=f"{member.client} {value}")
    added += [
        (replace(first, member=held), value),
        (replace(first, member=replace(member, name=f"{member.name} {value}")), value),
        (replace(first, fact=value), value),
        (replace(first, by=replace(first.by, name=value)), value),
    ]
    problems = [problem for entry, value in added for problem in screened(record, entry, value)]
    if any(record.entries(name) for name in {entry.member for entry, _ in added}):
        problems.append("it kept an entry that holds a secret's shape")
    return problems


def _onboarding_waits_for_the_clients_approval(
    record: MemberRecord, member: MemberName
) -> list[str]:
    """Onboarding's entry is refused until the client approves the onboarding proposed last, and an
    answer to any other onboarding is refused."""
    proposed, approval = onboarding_approved(member)
    entry = onboarded(member)
    problems = refused(
        record, entry, RefusedOnboardingError, "onboarding's entry with none proposed"
    )
    record.add(proposed)
    problems += refused(record, entry, RefusedOnboardingError, "onboarding's entry not approved")
    other = replace(proposed, npm=not proposed.npm)
    stale = replace(approval, fingerprint=other.fingerprint)
    problems += refused(record, stale, RefusedOnboardingError, "an answer to another onboarding")
    record.add(approval)
    changed = replace(entry, commands=())
    problems += refused(record, changed, RefusedOnboardingError, "a footprint not approved")
    record.add(entry)
    if not are_same(record.entries(member), (proposed, approval, entry)):
        problems.append("onboarding's entry, once approved, isn't what comes back")
    return problems


POINTS: tuple[Callable[[MemberRecord, MemberName], list[str]], ...] = (
    _no_entries,
    _each_comes_back,
    _only_its_own_member,
    _a_repeat_adds_nothing,
    _a_conflict_raises,
    _an_unknown_kind_is_refused,
    _a_secret_is_refused,
    _onboarding_waits_for_the_clients_approval,
)
