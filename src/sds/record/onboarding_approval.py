"""Which onboarding the client may answer, whether they approved it, and what the member's record
refuses for it (HQ decision D-174; rules 7 and 31).

The onboarding the client may answer, and the only one that may come in force, is the latest one
proposed: the last `OnboardingProposed` in the member's record. It's approved when the record holds
the client's approval naming its fingerprint. An earlier proposal's answer approves nothing once a
new one is proposed. That says nothing of the onboarding in force, which stays so whatever is
proposed after it: `sds.record.onboarding_in_force` gives that one.

A proposal asks what an earlier one asked (`asked_before`) when both replace the same onboarding in
force and differ in nothing but what couldn't be read, or why. That changes nothing the client
decides: which features are on follows from what's missing and each feature's answer. So a read that
fails for another reason never asks the client again what they refused.

The member's record refuses three entries, inside the member's lock, after its repeat check:

- an `OnboardingAnswered` that doesn't answer the latest onboarding proposed, or with none
  proposed: a stale fingerprint never records an answer;
- an `Onboarded` before the client has approved the latest onboarding proposed, or whose footprint
  isn't the one approved: nothing is recorded as onboarded before that;
- the fact that puts a correction in force, unless it's the Warden's, the member is onboarded, and
  it names the latest onboarding proposed, which the client has approved.

**An approved takeover is applied by nothing yet.** Once the client approves an onboarding that
takes over an existing app (`take_over`), the record still refuses both of the last two: the member
is onboarded only once the app has been taken over, and this release has no code that does it.
`take_over_approved` gives that onboarding, and still does once another is proposed after it.
"""

from collections.abc import Sequence
from typing import Final

from sds.identity_and_secrets.values import Fingerprint
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import Onboarded
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed
from sds.record.onboarding_in_force import IN_FORCE, created_by, in_force, is_a_correction

NOT_TAKEN_OVER: Final = "the app it takes over hasn't been taken over yet"


def latest_proposed(entries: Sequence[MemberEntry]) -> OnboardingProposed | None:
    proposed = [entry for entry in entries if type(entry) is OnboardingProposed]
    return proposed[-1] if proposed else None


def answer_to(
    entries: Sequence[MemberEntry], proposed: OnboardingProposed
) -> OnboardingAnswered | None:
    """The client's answer to `proposed`, or None when it has none."""
    fingerprint = proposed.fingerprint
    return next(
        (
            entry
            for entry in entries
            if type(entry) is OnboardingAnswered and entry.fingerprint == fingerprint
        ),
        None,
    )


def approved(entries: Sequence[MemberEntry]) -> OnboardingProposed | None:
    """The latest onboarding proposed, when the client approved it; otherwise None."""
    proposed = latest_proposed(entries)
    if proposed is None:
        return None
    answer = answer_to(entries, proposed)
    return proposed if answer is not None and answer.answer is Answer.APPROVE else None


def take_over_approved(entries: Sequence[MemberEntry]) -> OnboardingProposed | None:
    """The last onboarding the client approved, when it takes over an app and isn't in force;
    otherwise None. One proposed after it changes nothing here until the client approves it."""
    agreed = {
        entry.fingerprint
        for entry in entries
        if type(entry) is OnboardingAnswered and entry.answer is Answer.APPROVE
    }
    proposed = [
        entry
        for entry in entries
        if type(entry) is OnboardingProposed and entry.fingerprint in agreed
    ]
    if not proposed or proposed[-1].take_over is None:
        return None
    force = in_force(entries)
    return None if force is not None and force.proposed == proposed[-1] else proposed[-1]


def replaced_now(entries: Sequence[MemberEntry]) -> Fingerprint | None:
    """The fingerprint of the proposal in force, which one proposed now replaces; None when no
    onboarding is in force, or the one in force was never proposed."""
    force = in_force(entries)
    return None if force is None or force.proposed is None else force.proposed.fingerprint


def says_what_it_creates(proposed: OnboardingProposed) -> bool:
    """Whether `proposed` gives the branch, port, and limits of all it creates: one written before
    those were doesn't, unless it creates nothing."""
    return proposed.creates is not None or not created_by(proposed)


def asked_before(
    entries: Sequence[MemberEntry], proposal: OnboardingProposed
) -> OnboardingProposed | None:
    """The last onboarding proposed that asks the client what `proposal` does, or None.

    One written before a proposal had all its parts is compared by the parts it has, and by what
    was in force when it was proposed. One that takes over an app never asks what one that doesn't
    asks. When it doesn't say what it creates, it asks the same only once refused: otherwise the
    client is asked again, to see what's created."""
    now = _asked(proposal, proposal.replaces)
    for at in reversed(range(len(entries))):
        earlier = entries[at]
        if type(earlier) is not OnboardingProposed:
            continue
        before = _asked(earlier, replaced_now(entries[:at]))
        if any(now[part] != held for part, held in before.items()):
            continue
        answered = answer_to(entries, earlier)
        refused = answered is not None and answered.answer is Answer.REFUSE
        if refused or says_what_it_creates(earlier):
            return earlier
    return None


def _asked(proposed: OnboardingProposed, replaces: Fingerprint | None) -> dict[str, object]:
    """What `proposed` asks the client: its content, less what couldn't be read and why."""
    said = {part: held for part, held in proposed.content().items() if part != "unread"}
    return {"take_over": None} | said | {"replaces": replaces}


def refusal_of_onboarding(kept: Sequence[MemberEntry], entry: MemberEntry) -> str | None:
    """Why the record refuses `entry`, given what it keeps for the member; None when it doesn't.
    Only an onboarding's answer, onboarding's entry, and a correction are ever refused here."""
    if type(entry) is OnboardingAnswered:
        proposed = latest_proposed(kept)
        if proposed is None:
            return "no onboarding is proposed for the member"
        if proposed.fingerprint != entry.fingerprint:
            return "it doesn't answer the onboarding proposed last"
    if type(entry) is Onboarded:
        proposed = approved(kept)
        if proposed is None:
            return "the client hasn't approved the onboarding proposed last"
        if proposed.footprint() != entry.footprint():
            return "its footprint isn't the one the client approved"
        if proposed.take_over is not None:
            return NOT_TAKEN_OVER
    if is_a_correction(entry):
        return _refusal_of_a_correction(kept, entry)
    return None


def _refusal_of_a_correction(kept: Sequence[MemberEntry], entry: MemberEntry) -> str | None:
    if entry.by.kind is not ActorKind.WARDEN:
        return "only the Warden puts a corrected onboarding in force"
    if in_force(kept) is None:
        return "the member isn't onboarded, so there's nothing to correct"
    proposed = approved(kept)
    if proposed is None or entry.name != IN_FORCE + proposed.name:
        return "it isn't the onboarding proposed last, approved by the client"
    return None if proposed.take_over is None else NOT_TAKEN_OVER
