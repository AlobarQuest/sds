"""Rule 31: an approval is tied to the fingerprint of the exact thing approved. The member's record
refuses an answer to any but the onboarding proposed last, and onboarding's entry whose footprint
isn't the one the client approved (D-174)."""

from dataclasses import replace

import pytest

from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberName
from sds.record.onboarding_in_force import correction_in_force
from sds.record.samples import NOON, WARDEN, approval_of, onboarded, onboarding_approved
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")
CORRECTED = replace(onboarded(MEMBER), databases=("database-resource-1",))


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


def test_rule_31_an_approval_of_an_earlier_correction_puts_nothing_in_force():
    record = InMemoryMemberRecord()
    proposed, approval = approval_of(CORRECTED)
    for entry in (*onboarding_approved(MEMBER), onboarded(MEMBER), proposed, approval):
        record.add(entry)
    later = replace(proposed, missing=())
    record.add(later)
    for named in (proposed, later):
        with pytest.raises(RefusedOnboardingError):
            record.add(correction_in_force(named, WARDEN, NOON))


def test_rule_31_a_correction_of_a_member_that_isnt_onboarded_is_refused():
    record = InMemoryMemberRecord()
    proposed, approval = onboarding_approved(MEMBER)
    record.add(proposed)
    record.add(approval)
    with pytest.raises(RefusedOnboardingError):
        record.add(correction_in_force(proposed, WARDEN, NOON))
