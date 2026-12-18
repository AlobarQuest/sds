"""Rule 31: an approval is tied to the fingerprint of the exact thing approved. The member's record
refuses an answer to any but the onboarding proposed last, and onboarding's entry whose footprint
isn't the one the client approved (D-174)."""

from dataclasses import replace

import pytest

from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberName
from sds.record.samples import onboarded, onboarding_approved
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")


def test_rule_31_an_answer_to_an_onboarding_not_proposed_last_is_refused():
    record = InMemoryMemberRecord()
    proposed, approval = onboarding_approved(MEMBER)
    record.add(proposed)
    record.add(replace(proposed, missing=()))
    with pytest.raises(RefusedOnboardingError):
        record.add(approval)


def test_rule_31_an_approval_of_an_earlier_proposal_approves_nothing_once_another_is_proposed():
    record = InMemoryMemberRecord()
    proposed, approval = onboarding_approved(MEMBER)
    record.add(proposed)
    record.add(approval)
    record.add(replace(proposed, missing=()))
    with pytest.raises(RefusedOnboardingError):
        record.add(onboarded(MEMBER))


def test_rule_31_onboarding_whose_footprint_isnt_the_one_approved_is_refused():
    record = InMemoryMemberRecord()
    for entry in onboarding_approved(MEMBER):
        record.add(entry)
    with pytest.raises(RefusedOnboardingError):
        record.add(replace(onboarded(MEMBER), commands=("test",)))
