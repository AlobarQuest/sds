"""The client's change to a directive or a version limit (rules 7, 11, 21, 28, 30, and 31). It
arrives on `POST /answers` (`sds.instance.web.client_paths`), told from the other answers by its
`directive`, the kind of change's name, or its `version_limit`, the dependency's name.

A change arrives with the member's name, what it changes, `set` or `remove`, the version to stay
below for a limit that's set, how many changes the page showed that its subject had had, the
client's signed login token, and when it arrived. The token is checked first, as for any answer
(D-106), then the change's fields (rule 30), then the member's record is read: the member must be
one of the client's onboarded ones.

The instance numbers the change: one more than the count the page showed. What the record holds
then says what becomes of it:

- The subject has had as many changes as the page showed: the change is added, as one entry naming
  the person the token checker names (rule 11). When another change is added between the read and
  the add, the two have one number, so the record refuses the second, and so does this.
- It has had exactly one more, and that one is this very change by the same person: it's the same
  change sent again, so it's stored, and nothing is added (rule 21).
- Anything else: the page is out of date, and the change is refused.

A directive is turned on only for a kind of change on offer (`DIRECTIVES_ON_OFFER`). One that's in
force for another kind can still be removed.

A refused change records nothing, and neither does one that couldn't check before the add. No
answer repeats the token or what arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.wire import MOST_CHANGES, REMOVE, SET
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    MEMBER_KEYS,
    ChecksALogin,
    a_character_it_cant_keep,
    has_a_zone,
    holds_the_token,
    is_text,
    over_a_cap,
    refusal_of,
    refusal_of_adding,
    who_asked,
    wrong_or_blank,
)
from sds.members_and_directives.kinds_of_change import DIRECTIVES_ON_OFFER, KINDS_OF_CHANGE
from sds.modules.github.dependency_name import a_dependency_name
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.changes_in_force import directive_standings, limit_standings
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_parts import DirectiveChanged, VersionLimitChanged
from sds.record.onboarding_in_force import in_force
from sds.record.onboardings import Onboardings
from sds.verify.major_version import is_a_release_version


@dataclass(frozen=True, kw_only=True)
class PartArrival:
    """A change as it arrives. Nothing here is checked until the path checks it.

    One of `directive` and `version_limit` names what it changes, and the other is None. `below` is
    None but for a limit that's set.
    """

    member: str
    directive: str | None
    version_limit: str | None
    answer: str
    below: str | None
    changes: int
    token: SecretValue = field(repr=False)
    at: datetime


def change_a_part(
    onboardings: Onboardings, checker: ChecksALogin, arrived: PartArrival
) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored adds
    an entry."""
    who = who_asked(checker, arrived.token, expects=ActorKind.PERSON_AT_THE_CLIENT)
    if isinstance(who, IntakeAnswer):
        return who
    refusal = _refusal_of_its_fields(arrived)
    if refusal is not None:
        return refusal
    change = _entry(onboardings.client, arrived, who)
    refusal = refusal_of(change, MEMBER_KEYS)
    if refusal is not None:
        return refusal
    try:
        entries = onboardings.entries(arrived.member)
        onboarded = in_force(entries) is not None
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text, which
        # can repeat the member's name or a row.
        return couldnt_check(f"the member's record couldn't be read: {type(error).__name__}")
    if not onboarded:
        return refused(Refusal.NOT_A_MEMBER)
    answer = _answer_of(entries, change)
    if answer is not None:
        return answer
    try:
        onboardings.add(change)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds. A
        # conflict is another change that has this one's number, so it was added first.
        return refusal_of_adding(error, Refusal.CHANGED_SINCE)
    return STORED


def _refusal_of_its_fields(arrived: PartArrival) -> IntakeAnswer | None:
    """The first field that's wrong, by its name and never its value; None when none is."""
    over = over_a_cap(
        ("member", arrived.member, KEY_TEXT_BYTES),
        ("version", arrived.below, KEY_TEXT_BYTES),
    )
    if over is not None:
        return over
    named = [each for each in (arrived.directive, arrived.version_limit) if each is not None]
    sets_a_limit = arrived.version_limit is not None and arrived.answer == SET
    wrong = wrong_or_blank(
        ("its member", is_text(arrived.member)),
        ("what it changes", [type(each) for each in named] == [str]),
        ("its answer", type(arrived.answer) is str and arrived.answer in (SET, REMOVE)),
        ("its version", (arrived.below is not None) is sets_a_limit),
        ("its count", type(arrived.changes) is int and 0 <= arrived.changes < MOST_CHANGES),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )
    if wrong:
        return refused(Refusal.NOT_AN_ANSWER, wrong)
    kept = a_character_it_cant_keep(("member", arrived.member))
    if kept is not None:
        return kept
    if arrived.version_limit is None:
        declared = arrived.directive in {kind.name for kind in KINDS_OF_CHANGE}
        return None if declared else refused(Refusal.NOT_ON_OFFER)
    try:
        dependency = a_dependency_name(arrived.version_limit)
    except ValueError:
        # Not swallowed: the change is refused, naming the dependency's name and not its value.
        return refused(Refusal.NOT_A_DEPENDENCY)
    if holds_the_token(arrived.token, dependency):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    if sets_a_limit and not is_a_release_version(arrived.below):
        return refused(Refusal.NOT_A_RELEASE_VERSION)
    return None


def _entry(client: str, arrived: PartArrival, who: Actor) -> DirectiveChanged | VersionLimitChanged:
    """The change as the record holds it, numbered one past the count the page showed."""
    member = MemberName(client=client, name=arrived.member)
    number = arrived.changes + 1
    if arrived.version_limit is None:
        return DirectiveChanged(
            member=member,
            by=who,
            at=arrived.at,
            number=number,
            kind=arrived.directive or "",
            on=arrived.answer == SET,
        )
    return VersionLimitChanged(
        member=member,
        by=who,
        at=arrived.at,
        number=number,
        dependency=arrived.version_limit,
        below=arrived.below,
    )


def _answer_of(
    entries: Sequence[MemberEntry], change: DirectiveChanged | VersionLimitChanged
) -> IntakeAnswer | None:
    """What the record holds makes of the change. None: it's the subject's next one."""
    standings = (
        directive_standings(entries)
        if isinstance(change, DirectiveChanged)
        else limit_standings(entries)
    )
    standing = standings.get(change.subject)
    had = 0 if standing is None else standing.changes
    if standing is not None and had == change.number and standing.newest == change:
        return STORED
    if had != change.number - 1:
        return refused(Refusal.CHANGED_SINCE)
    if isinstance(change, DirectiveChanged):
        # A kind on offer is turned on or off; any other is only turned off, while it's in force.
        offered = change.kind in {kind.name for kind in DIRECTIVES_ON_OFFER}
        removes = not change.on and standing is not None and standing.in_force
        if not (offered or removes):
            return refused(Refusal.NOT_ON_OFFER)
    return None
