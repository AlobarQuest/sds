"""Which onboarding the client may answer, whether they approved it, and what the member's record
refuses for it (HQ decision D-174; rules 7 and 31).

The onboarding the client may answer, and the only one that may come in force, is the latest one
proposed: the last `OnboardingProposed` in the member's record. It's approved when the record holds
the client's approval naming its fingerprint. An earlier proposal's answer approves nothing once a
new one is proposed. That says nothing of the onboarding in force, which stays so whatever is
proposed after it: `sds.record.onboarding_in_force` gives that one.

The member's record refuses three entries, inside the member's lock, after its repeat check:

- an `OnboardingAnswered` that doesn't answer the latest onboarding proposed, or with none
  proposed: a stale fingerprint never records an answer;
- an `Onboarded` before the client has approved the latest onboarding proposed, or whose footprint
  isn't the one approved: nothing is recorded as onboarded before that;
- the fact that puts a correction in force, unless it's the Warden's, the member is onboarded, and
  it names the latest onboarding proposed, which the client has approved.
"""

from collections.abc import Sequence

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import Onboarded
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed
from sds.record.onboarding_in_force import IN_FORCE, in_force, is_a_correction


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
    return None
