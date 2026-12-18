"""Rule 21: a step run a second time does no harm. Each run of the onboarding command does only the
next step, so running it again, at any step, adds nothing twice and creates nothing twice."""

from sds.members_and_directives.onboard import Step
from sds.record.member_parts import Onboarded
from sds.record.onboarding_entries import OnboardingProposed
from tests.members_and_directives.onboarding.conftest import MEMBER, answer


def test_rule_21_running_onboarding_again_at_each_step_adds_and_creates_nothing_twice(
    run, record, landlord
):
    assert [run().step, run().step] == [Step.PROPOSED, Step.AWAITING]
    answer(record)
    assert [run().step, run().step] == [Step.ONBOARDED, Step.ALREADY_ONBOARDED]
    kinds = [type(entry) for entry in record.entries(MEMBER)]
    assert (kinds.count(OnboardingProposed), kinds.count(Onboarded)) == (1, 1)
    resources = [ask.resource for _, ask in landlord.asked]
    assert len(resources) == len(set(resources))
