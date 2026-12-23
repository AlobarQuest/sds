"""The onboarding command's steps for one member (HQ decision D-174; rules 7, 11, 21, 25, 30, 31).

`onboard` reads the member's record and does the next step, so running it again is always safe:

1. With onboarding's entry on the record, it adds nothing: already onboarded, or, for another
   footprint, refused.
2. With no onboarding proposed for this file, it asks the landlord for the client's Change Manager,
   which must be there before the client can approve; asked again, the landlord answers the same
   name. It then runs the readiness checks and proposes the footprint, what's missing, and each
   feature's answer, as the Warden's `OnboardingProposed`, and stops: the client approves it in
   Change Manager. The checks push one branch to the member's repository and wait for its checks,
   up to a time limit, unless the file says those checks hold a production secret. A proposal is for
   this file when it holds the file's footprint; lists, as onboarding creates it, just what the
   file's `[creates]` creates; and says those checks hold a production secret just when the file
   does.
3. With it proposed and unanswered, it stops, and asks and adds nothing.
4. With it refused, it stops. A new proposal is a run with a changed file.
5. With it approved, it asks the landlord to create each database, then the app, the file names,
   and adds onboarding's entry with the features on. A create refused or couldn't check stops it
   with the reason in fixed words, and nothing is recorded as onboarded. Running it again asks
   every create again, which is safe: the landlord answers a name it already created for the
   client with that resource, and creates nothing second (B7).

The features on are those the approved proposal passed, and Backups, whose only unread items are
the databases onboarding creates, once each of their creates is answered created: the create's
caller checks that reply names exactly the database asked (HQ's call: no other landlord ask).
Deploy for an app onboarding creates stays off: nothing is at its addresses yet.

A record that can't be read or added to, and a landlord's ask or a reader that raises, is couldn't
check, named by the error's type alone, which repeats no row, address, or ask.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from typing import Final, Protocol

from sds.checks.result import Answer as CheckAnswer
from sds.identity_and_secrets.landlord_create_app import AppAsk
from sds.identity_and_secrets.landlord_create_change_manager import ChangeManagerAsk
from sds.identity_and_secrets.landlord_create_database import DatabaseAsk
from sds.identity_and_secrets.landlord_create_reply import Create, CreateAnswer
from sds.members_and_directives.onboarding_file import Creates
from sds.members_and_directives.readiness import AddedBy, Missing, ReadyFor
from sds.members_and_directives.readiness_checks import (
    APP_ITEM,
    Readers,
    database_item,
    readiness_of,
)
from sds.members_and_directives.update_readiness import SECRETS_ITEM
from sds.modules.github.repository_token import NO_TOKEN
from sds.orchestrator.entries import Answer, ConflictError
from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import Onboarded
from sds.record.member_record import MemberRecord
from sds.record.onboarding_approval import answer_to, latest_proposed
from sds.record.onboarding_entries import OnboardingProposed

ANOTHER: Final = "another onboarding is on the record for the member"
PROPOSED_BEFORE: Final = (
    "this onboarding was proposed before, and can't be proposed last again: change the file"
)
PROPOSED_BY_ANOTHER: Final = "this onboarding is proposed on the record by another name"
NOT_APPROVED: Final = "the record refuses onboarding's entry: the client hasn't approved it"


class Step(Enum):
    """Where a run stopped."""

    ONBOARDED = "onboarding's entry is on the record"
    ALREADY_ONBOARDED = "onboarding's entry is already on the record"
    PROPOSED = "the onboarding is proposed: the client approves it in Change Manager"
    AWAITING = "the client hasn't answered the onboarding proposed last"
    REFUSED_BY_THE_CLIENT = "the client refused the onboarding proposed last"
    REFUSED = "onboarding is refused"
    COULDNT_CHECK = "couldn't check: onboarding stopped"


@dataclass(frozen=True)
class Outcome:
    """The step a run stopped at, and, for refused and couldn't check, why, in fixed words."""

    step: Step
    reason: str = ""


class Creator(Protocol):
    """The landlord's three onboarding creates, as `CreateCaller` asks them."""

    def create_app(self, ask: AppAsk) -> CreateAnswer: ...
    def create_database(self, ask: DatabaseAsk) -> CreateAnswer: ...
    def create_change_manager(self, ask: ChangeManagerAsk) -> CreateAnswer: ...


@dataclass(frozen=True)
class Onboarding:
    """The member's record; the landlord's creates; and the readers for a footprint's readiness, or
    None when the secret store module gave no GitHub token."""

    record: MemberRecord
    landlord: Creator
    readers: Callable[[Onboarded], Readers | None]


def onboard(
    footprint: Onboarded, creates: Creates, checks_hold_secrets: bool, parts: Onboarding
) -> Outcome:
    """The next step of onboarding `footprint`'s member, which the file gives with `creates` and
    `checks_hold_secrets`. What it adds is by `footprint`'s actor, at its time."""
    try:
        entries = parts.record.entries(footprint.member)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type; its text can hold a row's.
        return _couldnt(f"the member's record couldn't be read: {type(error).__name__}")
    kept = next((entry for entry in entries if type(entry) is Onboarded), None)
    if kept is not None:
        if kept.footprint() == footprint.footprint():
            return Outcome(Step.ALREADY_ONBOARDED)
        return Outcome(Step.REFUSED, ANOTHER)
    proposed = latest_proposed(entries)
    asked = proposed is not None and _for_the_file(
        proposed, footprint, creates, checks_hold_secrets
    )
    if proposed is not None and asked:
        answered = answer_to(entries, proposed)
        if answered is None:
            return Outcome(Step.AWAITING)
        if answered.answer is not Answer.APPROVE:
            return Outcome(Step.REFUSED_BY_THE_CLIENT)
    try:
        if proposed is None or not asked:
            return _propose(footprint, creates, checks_hold_secrets, entries, parts)
        return _create_and_record(footprint, creates, proposed, parts)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type alone; a landlord's or a
        # reader's error text can hold an address or what was sent.
        return _couldnt(f"onboarding stopped: {type(error).__name__}")


def features_on(proposed: OnboardingProposed, creates: Creates) -> tuple[ReadyFor, ...]:
    """The features on once `creates` is created: those `proposed` passed, and Backups when it
    couldn't be checked only because onboarding creates every one of the member's databases."""
    answers = dict(proposed.readiness)
    on = {feature for feature, answer in answers.items() if answer is CheckAnswer.PASSED}
    if answers.get(ReadyFor.BACKUPS) is CheckAnswer.COULDNT_CHECK and set(proposed.databases) <= {
        each.resource for each in creates.databases
    }:
        on.add(ReadyFor.BACKUPS)
    return tuple(feature for feature in ReadyFor if feature in on)


def _for_the_file(
    proposed: OnboardingProposed, footprint: Onboarded, creates: Creates, checks_hold_secrets: bool
) -> bool:
    """Whether `proposed` holds the file's footprint, lists, as onboarding creates it, just what
    the file creates, and says the checks hold a production secret just when the file does."""
    said = any(item.what == SECRETS_ITEM for _, item in proposed.missing)
    if said is not checks_hold_secrets:
        return False
    created = {item for _, item in proposed.missing if item.added_by is AddedBy.ONBOARDING}
    return proposed.footprint() == footprint.footprint() and created == _created_items(creates)


def _created_items(creates: Creates) -> set[Missing]:
    app = set() if creates.app is None else {Missing(APP_ITEM, AddedBy.ONBOARDING)}
    names = (each.resource for each in creates.databases)
    return app | {Missing(database_item(name), AddedBy.ONBOARDING) for name in names}


def _propose(
    footprint: Onboarded,
    creates: Creates,
    checks_hold_secrets: bool,
    entries: Sequence[MemberEntry],
    parts: Onboarding,
) -> Outcome:
    asked = parts.landlord.create_change_manager(creates.change_manager)
    if asked.answer is not Create.CREATED:
        return _not_created("the client's Change Manager", asked)
    readers = parts.readers(footprint)
    if readers is None:
        return _couldnt(NO_TOKEN)
    readiness = readiness_of(footprint, creates.names, checks_hold_secrets, readers)
    proposal = OnboardingProposed.of(footprint, readiness)
    if any(type(each) is OnboardingProposed and each.name == proposal.name for each in entries):
        return Outcome(Step.REFUSED, PROPOSED_BEFORE)
    return _add(parts.record, proposal, PROPOSED_BY_ANOTHER) or Outcome(Step.PROPOSED)


def _create_and_record(
    footprint: Onboarded, creates: Creates, proposed: OnboardingProposed, parts: Onboarding
) -> Outcome:
    landlord = parts.landlord
    for ask in creates.databases:
        asked = landlord.create_database(ask)
        if asked.answer is not Create.CREATED:
            return _not_created(f"the database {ask.resource}", asked)
    if creates.app is not None:
        asked = landlord.create_app(creates.app)
        if asked.answer is not Create.CREATED:
            return _not_created(f"the app {creates.app.resource}", asked)
    entry = replace(footprint, features=features_on(proposed, creates))
    return _add(parts.record, entry, ANOTHER) or Outcome(Step.ONBOARDED)


def _add(record: MemberRecord, entry: MemberEntry, conflict: str) -> Outcome | None:
    """None once `entry` is on the record; otherwise why it isn't, `conflict` for a conflict."""
    try:
        record.add(entry)
    except ConflictError:
        # Not swallowed: refused, and what's kept stays as it was.
        return Outcome(Step.REFUSED, conflict)
    except RefusedOnboardingError:
        # Not swallowed: refused; the record adds nothing before the client's approval.
        return Outcome(Step.REFUSED, NOT_APPROVED)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type; its text can hold a row's.
        return _couldnt(f"the member's record couldn't be added to: {type(error).__name__}")
    return None


def _not_created(what: str, asked: CreateAnswer) -> Outcome:
    if asked.answer is Create.REFUSED and asked.refusal is not None:
        return Outcome(Step.REFUSED, f"the landlord refused {what}: {asked.refusal.value}")
    return _couldnt(f"the landlord couldn't create {what}: {asked.reason}")


def _couldnt(reason: str) -> Outcome:
    return Outcome(Step.COULDNT_CHECK, reason)
