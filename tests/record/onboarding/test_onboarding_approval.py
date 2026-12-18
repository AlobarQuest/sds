"""Whether a member's onboarding is approved: passed, failed, or couldn't check (D-174)."""

from dataclasses import replace

from sds.checks.result import Answer
from sds.orchestrator.entries import Answer as ClientsAnswer
from sds.record.member_entries import MemberName
from sds.record.onboarding_approval import onboarding_approval
from sds.record.samples import onboarding_approved
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")


class Unreadable(InMemoryMemberRecord):
    def entries(self, member):
        raise LookupError("a row held made-up-row-text")


def approval_of(*entries):
    record = InMemoryMemberRecord()
    for entry in entries:
        record.add(entry)
    return onboarding_approval(record, MEMBER)


def test_an_approved_onboarding_is_passed():
    assert approval_of(*onboarding_approved(MEMBER)).answer is Answer.PASSED


def test_none_proposed_unanswered_or_refused_is_failed():
    proposed, approval = onboarding_approved(MEMBER)
    refusal = replace(approval, answer=ClientsAnswer.REFUSE)
    for entries in ((), (proposed,), (proposed, refusal)):
        assert approval_of(*entries).answer is Answer.FAILED


def test_an_approval_of_an_earlier_proposal_is_failed():
    proposed, approval = onboarding_approved(MEMBER)
    assert approval_of(proposed, approval, replace(proposed, missing=())).answer is Answer.FAILED


def test_a_record_that_cant_be_read_is_couldnt_check_and_repeats_no_row():
    result = onboarding_approval(Unreadable(), MEMBER)
    assert result.answer is Answer.COULDNT_CHECK
    assert "made-up-row-text" not in result.reason
