"""Rule 21, for the record's password: a run that ends between any two steps is finished by asking
again after a restart, with no person, whichever value the role has, and the instance reaches its
record all the while."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.rotation_call import Outcome, Why
from tests.identity_and_secrets.record_rotation.conftest import SECRET, WORK, StoppedError


def finished(world, asked):
    """The switch, asked again by the instance after a restart, and the rest."""
    world.new_instance()
    assert world.instance_connects()
    assert world.switch(asked).outcome is Outcome.DONE
    temporary, made, kept, _ = asked
    assert world.vault.main[SECRET].fingerprint == made
    assert world.signs_in(world.vault.main[SECRET]) is Answer.PASSED
    assert world.signs_in(world.old) is Answer.FAILED
    assert world.rotation.confirm(SECRET).outcome is Outcome.DONE
    assert world.rotation.delete(WORK, SECRET, temporary).outcome is Outcome.DONE
    world.new_instance()
    assert world.rotation.delete_kept(WORK, SECRET, kept).outcome is Outcome.DONE
    assert world.vault.temporaries == {}


# Each act of the switch, in order: the role changes, the secret takes the new value, and the
# temporary the old. The run ends right before one, or right after.
ACTS = ("change", "write_value", "write_temporary")


@pytest.mark.parametrize("act", ACTS)
@pytest.mark.parametrize("when", ["before", "after"])
def test_rule_21_a_run_that_ends_at_any_act_of_the_switch_is_finished_after_a_restart(
    world, act, when
):
    asked = world.ready()
    world.ends_at = (when, act)
    outcome = None
    try:
        outcome = world.switch(asked).outcome
    except StoppedError:
        pass
    assert outcome is not Outcome.DONE
    live = world.old if (when, act) == ("before", "change") else world.new
    assert world.signs_in(live) is Answer.PASSED

    finished(world, asked)


@pytest.mark.parametrize("steps", ["made", "checked", "kept"])
def test_rule_21_a_run_that_ends_before_the_switch_goes_on_from_there(world, steps):
    temporary, made = world.made()
    if steps != "made":
        assert world.rotation.check(WORK, SECRET, temporary).outcome is Outcome.DONE
    if steps == "kept":
        world.kept(temporary, made)

    world.new_instance()
    assert world.instance_connects()
    assert world.rotation.check(WORK, SECRET, temporary).outcome is Outcome.DONE
    kept, old = world.kept(temporary, made)
    finished(world, (temporary, made, kept, old))


def test_rule_21_a_switch_asked_again_once_its_done_changes_nothing(world):
    asked = world.ready()
    assert world.switch(asked).outcome is Outcome.DONE
    before = world.landlord.asked
    assert world.switch(asked).outcome is Outcome.DONE
    assert world.landlord.asked == before


def test_rule_21_a_change_whose_reply_was_lost_is_couldnt_check_and_then_found(world):
    asked = world.ready()
    world.landlord.loses = True
    answer = world.switch(asked)
    assert (answer.outcome, answer.why) == (Outcome.COULDNT_CHECK, Why.PLACE_COULDNT_CHECK)

    before = world.landlord.asked
    finished(world, asked)
    assert world.landlord.asked == before


def test_rule_21_a_temporary_lost_once_the_role_changed_puts_the_old_value_back(world):
    asked = world.ready()
    world.landlord.loses = True
    world.switch(asked)
    world.landlord.loses = False
    del world.vault.temporaries[asked[0]]

    answer = world.switch(asked)
    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.NO_TEMPORARY_VALUE)
    assert world.signs_in(world.old) is Answer.PASSED


def test_rule_21_a_next_rotation_finds_the_value_a_closed_one_left_the_role_with(world):
    """The Warden closed a rotation whose switch changed the role and stopped there: the secret
    holds a value the role no longer has, and the temporary secret the one it has."""
    asked = world.ready()
    world.landlord.loses = True
    world.switch(asked)
    world.landlord.loses = False
    left = world.vault.temporaries[asked[0]][2]

    world.new_instance()
    temporary = world.rotation.make("another made-up rotation", SECRET).temporary
    answer = world.rotation.check("another made-up rotation", SECRET, temporary)
    assert answer.outcome is Outcome.DONE
    assert world.vault.main[SECRET] == left
    assert world.signs_in(left) is Answer.PASSED
