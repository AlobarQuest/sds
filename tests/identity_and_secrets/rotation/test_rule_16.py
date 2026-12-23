"""Rule 16, for a rotation: SDS checks the switch itself. Once the new value is placed, it checks at
once that Change Manager is healthy, that the value Change Manager holds now opens the instance's
paths, as Change Manager's own check finds, and that the old one is refused. It takes no one's
word, not even the landlord's that the value was placed. A failed check puts the old value back,
and couldn't check is never reported as passed."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.rotation_call import Outcome, Why
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, SECRET, made, switched


def test_rule_16_a_switch_passes_only_when_the_new_value_opens_and_the_old_is_refused(world):
    temporary = made(world)

    answer = switched(world, temporary)

    assert answer.outcome is Outcome.DONE
    assert world.change_manager.placed == NEW
    assert world.instance.opens(NEW) is Answer.PASSED
    assert world.instance.opens(OLD) is Answer.FAILED
    assert world.vault.main[SECRET] == NEW
    assert world.vault.temporaries[temporary][2] == OLD


def test_rule_16_an_old_value_that_still_opens_the_paths_fails_and_is_put_back(world):
    temporary = made(world)
    world.instance.broken = Answer.PASSED

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.OLD_OPENS)
    assert world.change_manager.placed == OLD
    assert world.instance.accepted.opens(OLD)
    assert not world.instance.accepted.opens(NEW)
    assert world.vault.main[SECRET] == OLD


def test_rule_16_an_old_value_placed_again_isnt_back_until_its_check_passes(world):
    """No value opens the paths, so neither the new value nor the old one put back passes."""
    temporary = made(world)
    world.instance.broken = Answer.FAILED

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.NOT_PUT_BACK, Why.NEW_REFUSED)
    assert world.change_manager.placed == OLD
    assert world.instance.accepted.opens(OLD) and world.instance.accepted.opens(NEW)
    assert world.vault.main[SECRET] == OLD


def test_rule_16_a_new_value_change_manager_didnt_take_fails_and_is_put_back(world):
    temporary = made(world)
    world.change_manager.takes = False

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.NEW_REFUSED)
    assert world.change_manager.places[-1] == OLD
    assert world.instance.accepted.opens(OLD)
    assert not world.instance.accepted.opens(NEW)
    assert world.vault.main[SECRET] == OLD


def test_rule_16_change_manager_not_healthy_fails_and_is_put_back(world):
    temporary = made(world)
    world.change_manager.healthy = Answer.FAILED

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.NOT_HEALTHY)
    assert world.change_manager.placed == OLD
    assert world.instance.accepted.opens(OLD)
    assert world.vault.main[SECRET] == OLD


@pytest.mark.parametrize(
    ("where", "outcome"), [("health", Outcome.FAILED), ("probe", Outcome.NOT_PUT_BACK)]
)
def test_rule_16_couldnt_check_is_never_passed(world, where, outcome):
    temporary = made(world)
    if where == "health":
        world.change_manager.healthy = Answer.COULDNT_CHECK
    else:
        world.instance.broken = Answer.COULDNT_CHECK

    answer = switched(world, temporary)

    assert answer.outcome is outcome
    assert answer.why in (Why.HEALTH_COULDNT_CHECK, Why.PATHS_COULDNT_CHECK)
    assert world.change_manager.placed == OLD
    assert world.vault.main[SECRET] == OLD


def test_rule_16_an_old_value_that_cant_be_put_back_is_said_so(world):
    temporary = made(world)
    world.change_manager.healthy = Answer.FAILED
    world.change_manager.refuse.add(OLD.reveal())

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.NOT_PUT_BACK, Why.NOT_HEALTHY)
    assert world.instance.accepted.opens(OLD) and world.instance.accepted.opens(NEW)
    assert world.vault.main[SECRET] == OLD
