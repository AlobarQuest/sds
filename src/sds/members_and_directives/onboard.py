"""The onboarding command's steps for one member (HQ decision D-174; rules 7, 11, 21, 25, 30, 31).

`onboard` reads the member's record and does the next step, so running it again is always safe:

1. With no onboarding proposed for this file, it asks the landlord for the client's Change Manager,
   which must be there before the client can approve; asked again, the landlord answers the same
   name. It then runs the readiness checks and proposes the footprint, what's missing, and each
   feature's answer, as the Warden's `OnboardingProposed`, and stops: the client approves it in
   Change Manager. The checks push one branch to the member's repository and wait for its checks,
   up to a time limit, unless the file says those checks hold a production secret. A proposal is for
   this file when it holds the file's footprint; gives just what the file's `[creates]` creates,
   each with its branch, port, and limits; and says those checks hold a production secret just when
   the file does. So what's created is what the client approved.
2. With it proposed and unanswered, it stops, and asks and adds nothing.
3. With it refused, it stops. A new proposal is a run with a changed file. One that differs only
   in what couldn't be read, or why, is no new proposal (`asked_before`).
4. With it approved, it asks the landlord to create each database, then the app, the file names,
   and adds onboarding's entry with the features on. A create refused or couldn't check stops it
   with the reason in fixed words, and nothing is recorded as onboarded. Running it again asks
   every create again, which is safe: the landlord answers a name it already created for the
   client with that resource, and creates nothing second (B7).

A file can take over an app that already runs, with the list the landlord keeps of what that would
take (`take_over_file`). The proposal then holds that list, with each backup's proof, so a changed
one is proposed again. It creates nothing.

Once the client has approved such a proposal, the landlord's own command moves the app, and nothing
here asks for it or finds out by a create (`take_over_move`):

- A run with the same files, and no file of the move, changes nothing and gives the approval that
  the move reads.
- With what the landlord printed of the move, and once that shows this very takeover as moved within
  the last hour, it adds onboarding's entry. It asks for no app and no database: they're there.
- Any other run is refused, so none creates an app or a database beside the one that runs. The one
  that goes on, while no move is given, takes over the same app with something changed, which is
  proposed in place of the one approved. That stays so whatever the client answers it, and then the
  one approved before can't be moved or onboarded.

From then on what was taken over is the member's, as what onboarding created is: it's never created
or taken over again, and a run given the takeover's files again goes on without them.

Run for a member that's onboarded, it corrects the onboarding by the same steps:

- It runs the readiness checks, and proposes what the file gives when its footprint or its
  readiness isn't the one in force. With neither changed, it proposes nothing. When a
  read that fails now leaves unknown whether a feature changed, or whether one that's on still
  passes, it's couldn't check, so a passing fault never asks the client to turn a feature off.
  So is a created app that's down: the record of work says Release deployed it, and it reports no
  running commit now.
- Until the client approves the new one, and after they refuse it, the last approved one stays in
  force. Readiness that was refused is proposed again only once it changes.
- The proposal names the one in force that it replaces, so a member can be corrected back to an
  earlier footprint: that's a new proposal, which the client approves again.
- Once approved, it creates only what onboarding didn't create for the member before, and then adds
  the fact that puts the correction in force (`sds.record.onboarding_in_force`).
- It removes nothing. `Outcome.left` names what the footprint in force names and the file's doesn't.
- Change Manager is there already, so it isn't asked for.

A proposal written before proposals gave the branch, port, and limits doesn't say all the client
approves. So one that creates something is proposed again, whole, unless the client refused it.

The features on are `features_once_created`'s, once each create is answered created: the create's
caller checks that reply names exactly the resource asked (HQ's call: no other landlord ask). They
are those the approved proposal passed; Backups, when a database is ready; and Deploy for an app
onboarding creates, when all that couldn't be read is at its addresses, since nothing answers there
before the first deploy. Until the record has that deploy, a run finds the same and proposes nothing
for it.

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
from sds.members_and_directives.onboarding_proposal import FeatureMissing
from sds.members_and_directives.readiness import (
    TAKING_IT_OVER,
    AddedBy,
    FeatureReadiness,
    Readiness,
    ReadyFor,
    Unread,
    database_item,
)
from sds.members_and_directives.readiness_checks import (
    DOWN,
    NOT_DEPLOYED,
    NOT_YET,
    PROOF_UNCHECKED,
    RUNNING_COMMIT,
    Readers,
    readiness_of,
)
from sds.members_and_directives.take_over_move import Shown, approval_of, why_not_moved
from sds.members_and_directives.take_over_proposed import TakeOver
from sds.members_and_directives.update_readiness import SECRETS_ITEM
from sds.modules.github.repository_token import NO_TOKEN
from sds.orchestrator.entries import Answer, ConflictError
from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import Onboarded
from sds.record.member_record import MemberRecord
from sds.record.onboarding_approval import (
    answer_to,
    asked_before,
    latest_proposed,
    replaced_now,
    says_what_it_creates,
    take_over_approved,
)
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.onboarding_in_force import (
    InForce,
    Taken,
    came_in_force,
    correction_in_force,
    created_by,
    features_once_created,
    taken_over,
    taken_over_by,
)

ANOTHER: Final = "another onboarding is on the record for the member"
PROPOSED_BEFORE: Final = (
    "this onboarding was proposed before, and can't be proposed last again: change the file"
)
PROPOSED_BY_ANOTHER: Final = "this onboarding is proposed on the record by another name"
# Why something couldn't be read that says how it is, not that a read failed.
KNOWN_UNREAD: Final = frozenset({NOT_YET, NOT_DEPLOYED, TAKING_IT_OVER, PROOF_UNCHECKED})
ANOTHER_THAN_APPROVED: Final = (
    "the client approved taking over the app, and this run's files aren't the ones they approved:"
    " give it those"
)
NOT_PROPOSED_LAST: Final = (
    "the client approved this takeover, and another one was proposed after it: only the one"
    " proposed last can be moved and onboarded"
)
CREATED_BEFORE: Final = "the file takes over an app or a database that onboarding created"
TAKEN_BEFORE: Final = (
    "an app or a database the file takes over was taken over before, by another name or id: take"
    " that part out of the file"
)
NOT_APPROVED: Final = "the record refuses onboarding's entry: the client hasn't approved it"


class Step(Enum):
    """Where a run stopped."""

    ONBOARDED = "onboarding's entry is on the record"
    ALREADY_ONBOARDED = "nothing changed: the onboarding the client approved stays in force"
    PROPOSED = "the onboarding is proposed: the client approves it in Change Manager"
    AWAITING = "the client hasn't answered the onboarding proposed last"
    REFUSED_BY_THE_CLIENT = "the client refused the onboarding proposed last"
    TO_MOVE = "the client approved taking over the app, and it isn't shown as moved yet"
    REFUSED = "onboarding is refused"
    COULDNT_CHECK = "couldn't check: onboarding stopped"


@dataclass(frozen=True)
class Outcome:
    """The step a run stopped at; for refused and couldn't check, why, in fixed words; what left the
    footprint in force, by the landlord's names, which still exists; and for an app that's to be
    moved, the file the landlord's move reads."""

    step: Step
    reason: str = ""
    left: tuple[str, ...] = ()
    approval: str = ""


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
    footprint: Onboarded,
    creates: Creates,
    checks_hold_secrets: bool,
    parts: Onboarding,
    take_over: TakeOver | None = None,
    moved: Shown | None = None,
) -> Outcome:
    """The next step of onboarding `footprint`'s member, which the file gives with `creates`,
    `checks_hold_secrets`, and what it takes over, if anything; `moved` is what the landlord printed
    of that app's move. What it adds is by `footprint`'s actor, at its time."""
    try:
        entries = parts.record.entries(footprint.member)
        came = came_in_force(entries)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type; its text can hold a row's.
        return _couldnt(f"the member's record couldn't be read: {type(error).__name__}")
    proposals = [each.proposed for each in came if each.proposed is not None]
    created = frozenset().union(*map(created_by, proposals))
    taken = frozenset().union(*map(taken_over_by, proposals))
    if take_over is not None and taken.issuperset(taken_over(footprint, take_over)):
        # It's been done: what it took is the member's, as in a run that isn't given it.
        take_over = None
    run = _Run(
        footprint=footprint,
        creates=creates.without(created | {each.name for each in taken}),
        created=created,
        taken=taken,
        checks_hold_secrets=checks_hold_secrets,
        take_over=take_over,
        moved=moved,
        entries=entries,
        force=came[-1] if came else None,
        parts=parts,
    )
    try:
        outcome = _next_step(run)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type alone; a landlord's or a
        # reader's error text can hold an address or what was sent.
        outcome = _couldnt(f"onboarding stopped: {type(error).__name__}")
    return replace(outcome, left=_left(run))


@dataclass(frozen=True, kw_only=True)
class _Run:
    """One run: what the file gives, less in `creates` what onboarding `created` for the member
    before, or had `taken` over, and less in `take_over` what it had; what the landlord printed of
    the app's move; the member's entries; and its onboarding in force, or None."""

    footprint: Onboarded
    creates: Creates
    created: frozenset[str]
    taken: frozenset[Taken]
    checks_hold_secrets: bool
    take_over: TakeOver | None
    moved: Shown | None
    entries: Sequence[MemberEntry]
    force: InForce | None
    parts: Onboarding

    @property
    def changes_the_footprint(self) -> bool:
        """Whether the file's footprint isn't the one in force."""
        force = self.force
        return force is None or force.onboarded.footprint() != self.footprint.footprint()

    @property
    def takes(self) -> frozenset[Taken]:
        """The app and databases it takes over, which nothing took over before."""
        if self.take_over is None:
            return frozenset()
        return frozenset(taken_over(self.footprint, self.take_over))

    @property
    def proofs(self) -> dict[str, CheckAnswer]:
        """The answer of the backup of each database it takes over, by the landlord's name."""
        if self.take_over is None:
            return {}
        taken = zip(self.footprint.databases, self.take_over.databases, strict=True)
        return {name: database.backup.answer for name, database in taken}


def _next_step(run: _Run) -> Outcome:
    agreed = take_over_approved(run.entries)
    if agreed is not None and (run.moved is not None or not _changes_the_takeover(agreed, run)):
        return _once_approved(agreed, run)
    if {each.name for each in run.takes} & run.created:
        return Outcome(Step.REFUSED, CREATED_BEFORE)
    if any(now.name == was.name or now.uuid == was.uuid for now in run.takes for was in run.taken):
        return Outcome(Step.REFUSED, TAKEN_BEFORE)
    proposed = latest_proposed(run.entries)
    came_already = run.force is not None and run.force.proposed == proposed
    if proposed is not None and not came_already and _for_the_file(proposed, run):
        answered = answer_to(run.entries, proposed)
        if answered is not None and answered.answer is Answer.REFUSE:
            if run.changes_the_footprint:
                return Outcome(Step.REFUSED_BY_THE_CLIENT)
        elif says_what_it_creates(proposed):
            if answered is None:
                return Outcome(Step.AWAITING)
            return _create_and_record(proposed, run)
    return _propose(run)


def _once_approved(agreed: OnboardingProposed, run: _Run) -> Outcome:
    """What a run does for `agreed`, the takeover the client approved that isn't in force yet: it
    gives the approval for the move, or puts it in force once the app is shown as moved."""
    if not _for_the_file(agreed, run):
        return Outcome(Step.REFUSED, ANOTHER_THAN_APPROVED)
    if agreed != latest_proposed(run.entries):
        return Outcome(Step.REFUSED, NOT_PROPOSED_LAST)
    if run.moved is None:
        return Outcome(Step.TO_MOVE, approval=approval_of(agreed))
    why = why_not_moved(run.moved, agreed, run.footprint.at)
    if why is not None:
        return Outcome(Step.REFUSED, f"the app isn't shown as moved: {why}")
    return _create_and_record(agreed, run)


def _changes_the_takeover(agreed: OnboardingProposed, run: _Run) -> bool:
    """Whether the run takes over the same app as `agreed`, the takeover the client approved, with
    something changed."""
    was, now = agreed.take_over, run.take_over
    if was is None or now is None or was.app.uuid != now.app.uuid:
        return False
    return not _for_the_file(agreed, run)


def _for_the_file(proposed: OnboardingProposed, run: _Run) -> bool:
    """Whether `proposed` holds the file's footprint, takes over just what this run does, creates
    just what this run does, with the same branch, port, and limits, and says the checks hold a
    production secret just when the file does. One that doesn't give those is compared by the names
    of what it creates."""
    said = any(item.what == SECRETS_ITEM for _, item in proposed.missing)
    if proposed.creates is None:
        creates_the_same = created_by(proposed) == run.creates.names
    else:
        creates_the_same = proposed.creates == run.creates.to_create
    return (
        said is run.checks_hold_secrets
        and proposed.footprint() == run.footprint.footprint()
        and proposed.take_over == run.take_over
        and creates_the_same
    )


def _propose(run: _Run) -> Outcome:
    footprint, creates, parts = run.footprint, run.creates, run.parts
    if run.force is None or run.force.proposed is None:
        asked = parts.landlord.create_change_manager(creates.change_manager)
        if asked.answer is not Create.CREATED:
            return _not_created("the client's Change Manager", asked)
    readers = parts.readers(footprint)
    if readers is None:
        return _couldnt(NO_TOKEN)
    readiness = readiness_of(
        footprint,
        creates.names,
        run.checks_hold_secrets,
        readers,
        created=run.created,
        taken_over=frozenset(each.name for each in run.taken | run.takes),
        proofs=run.proofs,
    )
    proposal = OnboardingProposed.of(
        footprint, readiness, creates.to_create, replaced_now(run.entries), run.take_over
    )
    stops = _nothing_to_propose(run, proposal, readiness)
    if stops is not None:
        return stops
    earlier = asked_before(run.entries, proposal)
    if earlier is not None:
        return _proposed_before(earlier, run.entries)
    return _add(parts.record, proposal, PROPOSED_BY_ANOTHER) or Outcome(Step.PROPOSED)


def _nothing_to_propose(
    run: _Run, proposal: OnboardingProposed, found: Readiness
) -> Outcome | None:
    """Why `proposal`, of what the readiness checks `found`, isn't proposed in place of the
    onboarding in force: neither its footprint nor its readiness changed, or something can't be read
    now, so whether a feature changed isn't known, from the one in force or from one the client
    refused last for the same file. None when it's to be proposed."""
    force = run.force
    if force is None or force.proposed is None:
        return None
    on = force.onboarded.features
    before = _answers(force.proposed, on)
    now = _answers(proposal, features_once_created(proposal))
    lacked = _lacks_from_outside(force.proposed)
    known = [(before, lacked)]
    changes = run.changes_the_footprint or bool(run.takes)
    refused = _refused_last(run)
    if refused is not None:
        answers = _answers(refused, features_once_created(refused))
        known.append((answers, _lacks_from_outside(refused)))
    unsure = [
        each.feature
        for each in found.features
        if any(item.reason == DOWN for item in each.unread)
        # An app taken over may be down before Release ever deployed it.
        or (each.feature in on and any(_is_no_commit(item) for item in each.unread))
        or (
            any(item.reason not in KNOWN_UNREAD for item in each.unread)
            and (
                each.feature in on
                if changes
                else any(
                    _may_only_seem_changed(each, answers.get(each.feature), lacks)
                    for answers, lacks in known
                )
            )
        )
    ]
    if unsure:
        names = ", ".join(feature.value for feature in unsure)
        return _couldnt(f"nothing is proposed: {names} can't be checked now")
    if changes or run.creates.names or (before, lacked) != (now, _lacks_from_outside(proposal)):
        return None
    return Outcome(Step.ALREADY_ONBOARDED)


def _is_no_commit(item: Unread) -> bool:
    """Whether the app reports no running commit, for no reason that's known."""
    return item.what == RUNNING_COMMIT and item.reason not in KNOWN_UNREAD


def _refused_last(run: _Run) -> OnboardingProposed | None:
    """The onboarding proposed last, when it's for the file and the client refused it."""
    proposed = latest_proposed(run.entries)
    if proposed is None or not _for_the_file(proposed, run):
        return None
    answered = answer_to(run.entries, proposed)
    return proposed if answered is not None and answered.answer is Answer.REFUSE else None


def _answers(proposed: OnboardingProposed, on: tuple[ReadyFor, ...]) -> dict[ReadyFor, CheckAnswer]:
    """Each feature's answer, passed for each that's `on`, whatever its check couldn't read."""
    return {
        feature: CheckAnswer.PASSED if feature in on else answer
        for feature, answer in proposed.readiness
    }


def _lacks_from_outside(proposed: OnboardingProposed) -> tuple[FeatureMissing, ...]:
    return tuple(each for each in proposed.missing if each[1].added_by is AddedBy.OUTSIDE_SDS)


def _may_only_seem_changed(
    found: FeatureReadiness, before: CheckAnswer | None, lacked: tuple[FeatureMissing, ...]
) -> bool:
    """Whether a feature with something unread was checked before and can't be now, or no longer
    lists something it lacked, which may be what's unread."""
    if found.answer is CheckAnswer.COULDNT_CHECK and before is not CheckAnswer.COULDNT_CHECK:
        return True
    had = {item for feature, item in lacked if feature is found.feature}
    return not had <= set(found.missing)


def _proposed_before(earlier: OnboardingProposed, entries: Sequence[MemberEntry]) -> Outcome:
    if earlier == latest_proposed(entries):
        answered = answer_to(entries, earlier)
        if answered is not None and answered.answer is Answer.REFUSE:
            return Outcome(Step.REFUSED_BY_THE_CLIENT)
    return Outcome(Step.REFUSED, PROPOSED_BEFORE)


def _create_and_record(proposed: OnboardingProposed, run: _Run) -> Outcome:
    creates, landlord, footprint = run.creates, run.parts.landlord, run.footprint
    for ask in creates.databases:
        asked = landlord.create_database(ask)
        if asked.answer is not Create.CREATED:
            return _not_created(f"the database {ask.resource}", asked)
    if creates.app is not None:
        asked = landlord.create_app(creates.app)
        if asked.answer is not Create.CREATED:
            return _not_created(f"the app {creates.app.resource}", asked)
    if run.force is None:
        entry = replace(footprint, features=features_once_created(proposed))
    else:
        entry = correction_in_force(proposed, footprint.by, footprint.at)
    return _add(run.parts.record, entry, ANOTHER) or Outcome(Step.ONBOARDED)


def _left(run: _Run) -> tuple[str, ...]:
    """What the footprint in force names that the file's doesn't, of what exists outside the record:
    the member's repository, app, and databases."""
    if run.force is None:
        return ()
    was, now = run.force.onboarded, run.footprint
    left = [] if was.resource == now.resource else [f"the repository {was.resource}"]
    if was.deploys is not None and (now.deploys is None or now.deploys.app != was.deploys.app):
        left.append(f"the app {was.deploys.app}")
    return (*left, *(database_item(name) for name in was.databases if name not in now.databases))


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
