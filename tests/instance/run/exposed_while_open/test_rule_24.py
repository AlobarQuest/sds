"""Rule 24: an exposed secret is dealt with at once, also while another rotation of it is open. The
report is a rotation of its own, which waits until the open one ends and then rotates the secret
again, by itself. The two never act at once."""

import pytest

from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import keep_done
from sds.intake.answers import Taken
from sds.orchestrator.entries import SecretToRotate, WhyRotate
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch


def both_rotate_in_turn(instance, first, second):
    """Runs both to their end: the first is done with what it asks before the second asks for
    anything, and the secret has the second's new value."""
    before = instance.value()
    instance.run_until(lambda: instance.is_finished(first) and instance.is_finished(second))

    assert instance.order() == [first, second]
    after = instance.value()
    assert instance.takes(after) and not instance.takes(before)
    # The second replaced the value the first made.
    kept = keep_done(second, instance.record.entries(second), 1)
    assert kept is not None and kept.old == instance.made(first)
    assert after.fingerprint == instance.made(second) != instance.made(first)


@pytest.mark.parametrize("step", [Step.MAKE, Step.KEEP, Step.SWITCH])
def test_rule_24_an_exposure_beside_a_scheduled_rotation_is_recorded_and_rotates_after_it(
    instance, step
):
    scheduled = instance.scheduled()
    instance.step_until_asked(scheduled, step)

    answer = instance.report()

    assert answer.taken is Taken.STORED and answer.work != scheduled
    [first] = [each for each in instance.record.entries(answer.work)]
    assert type(first) is SecretToRotate and first.why is WhyRotate.EXPOSED
    both_rotate_in_turn(instance, scheduled, answer.work)


def test_rule_24_an_exposure_beside_a_rotation_that_hasnt_begun_rotates_after_it(instance):
    scheduled = instance.scheduled()

    both_rotate_in_turn(instance, scheduled, instance.report().work)


def test_rule_24_an_exposure_under_the_stop_beside_an_open_rotation_is_recorded_and_waits(
    instance, stop, hub
):
    scheduled = instance.scheduled()
    instance.step_until_asked(scheduled, Step.SWITCH)
    stop.switch = Switch.STOPPED

    work = instance.report().work
    instance.passes.run(2)
    assert len(instance.record.entries(work)) == 1
    [told] = [each for each in hub.sent if "is exposed" in each["title"]]
    assert instance.secret in told["message"] and "stop" in told["message"]

    stop.switch = Switch.CLEAR
    both_rotate_in_turn(instance, scheduled, work)


def test_rule_24_an_exposure_beside_a_stuck_rotation_rotates_once_the_warden_closes_that_one(
    instance,
):
    scheduled = instance.scheduled()
    instance.until_stuck(scheduled)

    work = instance.report().work
    instance.breaks(False)
    instance.passes.run(3)
    assert instance.asked(work) == []
    assert instance.place(work).stage is Stage.MAKE

    instance.closed(scheduled)
    instance.run_until(lambda: instance.is_finished(work))
    assert instance.order() == [scheduled, work]
    assert instance.takes(instance.value())


def test_rule_24_an_exposure_from_an_exposures_switch_on_is_a_rotation_of_its_own(instance):
    first = instance.report().work
    instance.step_until_asked(first, Step.SWITCH)

    second = instance.report("another made-up Warden").work

    assert second != first
    both_rotate_in_turn(instance, first, second)
