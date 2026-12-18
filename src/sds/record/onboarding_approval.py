"""Whether a member's onboarding is approved, and what the member's record refuses for it (HQ
decision D-174; rules 7 and 31).

The onboarding that counts is the latest one proposed: the last `OnboardingProposed` in the
member's record. It's approved when the record holds the client's approval naming its
fingerprint. An earlier proposal's answer approves nothing once a new one is proposed.

The member's record refuses two entries, inside the member's lock, after its repeat check:

- an `OnboardingAnswered` that doesn't answer the latest onboarding proposed, or with none
  proposed: a stale fingerprint never records an answer;
- an `Onboarded` before the client has approved the latest onboarding proposed, or whose footprint
  isn't the one approved: nothing is recorded as onboarded before that.

`onboarding_approval` is the question the onboarding command asks of the record: passed when the
member's onboarding is approved, failed when it isn't (none proposed, unanswered, or refused), and
couldn't check when the record can't be read. Its reason names why by the error's type, never its
text, which can hold a row's.
"""

from collections.abc import Sequence

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_parts import Onboarded
from sds.record.member_record import MemberRecord
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed

CHECK = "the member's onboarding is approved"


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
    Only an onboarding's answer and onboarding's entry are ever refused here."""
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
    return None


def onboarding_approval(record: MemberRecord, member: MemberName) -> Result:
    """Passed, failed, or couldn't check: whether the member's onboarding is approved."""
    return run_check(CHECK, lambda: _found(record, member))


def _found(record: MemberRecord, member: MemberName) -> Found:
    things = "onboardings proposed"
    try:
        entries = record.entries(member)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type; its text can hold a row's.
        why = f"the member's record couldn't be read: {type(error).__name__}"
        return Found(0, things, unchecked=(why,))
    proposed = latest_proposed(entries)
    if proposed is None:
        return Found(0, things, problems=("no onboarding is proposed for the member",))
    answer = answer_to(entries, proposed)
    if answer is None:
        problem = "the client hasn't answered the onboarding proposed last"
    elif answer.answer is not Answer.APPROVE:
        problem = "the client refused the onboarding proposed last"
    else:
        return Found(1, things)
    return Found(1, things, problems=(problem,))
