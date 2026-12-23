"""Rule 21: a step run a second time does no harm. Each run of the onboarding command does only the
next step, so running it again, at any step, adds nothing twice and creates nothing twice."""

from sds.members_and_directives.onboard import Step
from sds.record.member_entries import Reported
from sds.record.member_parts import Onboarded
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    MEMBER,
    WITH_ANOTHER_DATABASE,
    answer,
)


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


def test_rule_21_a_correction_run_again_at_each_step_adds_and_creates_nothing_twice(
    run, onboarded, record, landlord
):
    steps = [run(WITH_ANOTHER_DATABASE).step for _ in range(2)]
    answer(record)
    steps += [run(WITH_ANOTHER_DATABASE).step for _ in range(2)]
    assert steps == [Step.PROPOSED, Step.AWAITING, Step.ONBOARDED, Step.ALREADY_ONBOARDED]
    kinds = [type(entry) for entry in record.entries(MEMBER)]
    assert (kinds.count(OnboardingProposed), kinds.count(Onboarded), kinds.count(Reported)) == (
        2,
        1,
        1,
    )
    assert [ask.resource for _, ask in landlord.asked] == [ANOTHER_DATABASE]


def test_rule_21_a_correction_interrupted_between_the_create_and_its_entry_can_be_run_again(
    run, onboarded, record, landlord, monkeypatch
):
    """The landlord answers a name it already created with that resource. So the run again asks for
    the same one, by the same name, and for nothing else."""
    run(WITH_ANOTHER_DATABASE)
    answer(record)

    def interrupted(entry):
        raise OSError("made-up-row-text")

    with monkeypatch.context() as patched:
        patched.setattr(record, "add", interrupted)
        assert run(WITH_ANOTHER_DATABASE).step is Step.COULDNT_CHECK
    force = in_force(record.entries(MEMBER))
    assert force is not None and ANOTHER_DATABASE not in force.onboarded.databases
    assert run(WITH_ANOTHER_DATABASE).step is Step.ONBOARDED
    first, again = landlord.asked
    assert first == again
    force = in_force(record.entries(MEMBER))
    assert force is not None and ANOTHER_DATABASE in force.onboarded.databases
