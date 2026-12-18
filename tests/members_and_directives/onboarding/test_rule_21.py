"""Rule 21: a step run a second time does no harm. Onboarding's entry added again adds nothing."""

from sds.members_and_directives.onboard_by_hand import ON_THE_RECORD
from sds.record.member_entries import MemberName
from sds.record.member_parts import Onboarded

MEMBER = MemberName(client="client-a", name="app-a")


def test_rule_21_adding_onboarding_a_second_time_changes_nothing(run, record):
    assert run() == ON_THE_RECORD
    first = record.entries(MEMBER)
    assert run() == ON_THE_RECORD
    assert record.entries(MEMBER) == first
    assert [type(entry) for entry in first].count(Onboarded) == 1
