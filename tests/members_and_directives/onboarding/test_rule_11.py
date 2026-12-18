"""Rule 11: the record names who acted. The onboarding command's proposal and onboarding's entry
name the Warden who ran it, and say onboarding was done by the command."""

from sds.record.member_parts import HowOnboarded, Onboarded
from sds.record.onboarding_entries import OnboardingProposed
from tests.members_and_directives.onboarding.conftest import MEMBER, WARDEN, answer


def test_rule_11_the_proposal_and_onboardings_entry_name_the_warden_who_ran_it(run, record):
    run()
    answer(record)
    run()
    proposed, _, onboarded = record.entries(MEMBER)
    assert (type(proposed), type(onboarded)) == (OnboardingProposed, Onboarded)
    assert proposed.by == onboarded.by == WARDEN
    assert onboarded.how is HowOnboarded.BY_THE_COMMAND
