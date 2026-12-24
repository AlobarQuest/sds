"""House rules 1 and 2, for the record's password: rotated in place on a real PostgreSQL, checked at
once, and put back when a check fails, with the record reachable at every step."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.record_rotation import new_password
from sds.identity_and_secrets.rotation_call import Outcome, Why
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.record_rotation.conftest import CHANGED, REFUSED, SECRET, WORK


def test_house_rule_1_the_records_password_is_rotated_in_place(world):
    asked = world.ready()
    assert world.switch(asked).outcome is Outcome.DONE

    new = world.vault.main[SECRET]
    assert new != world.old
    assert world.signs_in(new) is Answer.PASSED
    assert world.signs_in(world.old) is Answer.FAILED

    temporary, _, kept, _ = asked
    assert world.rotation.confirm(SECRET).outcome is Outcome.DONE
    assert world.rotation.delete(WORK, SECRET, temporary).outcome is Outcome.DONE
    assert world.rotation.delete_kept(WORK, SECRET, kept).outcome is Outcome.DONE
    assert world.vault.temporaries == {}


def test_house_rule_1_the_new_value_is_stored_before_the_role_changes(world):
    asked = world.ready()
    held = []
    change = world.landlord.change

    def looks_first(verifier):
        held.append({value for _, _, value in world.vault.temporaries.values()})
        return change(verifier)

    world.landlord.change = looks_first
    world.new_instance()
    assert world.switch(asked).outcome is Outcome.DONE
    assert world.vault.main[SECRET] in held[0]


def test_house_rule_1_a_role_given_neither_value_is_given_the_new_one_at_the_next_try(world):
    asked = world.ready()
    change = world.landlord.change
    world.landlord.change = lambda verifier: change(SecretValue("made-up-other-value"))
    world.new_instance()
    assert world.switch(asked).outcome is Outcome.COULDNT_CHECK

    world.landlord.change = change
    world.new_instance()
    assert world.switch(asked).outcome is Outcome.DONE
    assert world.signs_in(world.vault.main[SECRET]) is Answer.PASSED


def test_house_rule_1_a_new_value_the_role_never_got_leaves_the_old_one_in_place(world):
    asked = world.ready()
    world.landlord.answer = CHANGED
    answer = world.switch(asked)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.NEW_REFUSED)
    assert world.vault.main[SECRET] == world.old
    assert world.signs_in(world.old) is Answer.PASSED


def test_house_rule_1_a_landlord_that_refuses_changed_nothing_so_the_old_value_still_stands(world):
    asked = world.ready()
    world.landlord.answer = REFUSED
    answer = world.switch(asked)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.PLACE_REFUSED)
    assert world.landlord.asked == 2  # One in the check, before the refusal, and one in the switch.
    assert world.vault.main[SECRET] == world.old
    assert world.signs_in(world.old) is Answer.PASSED


def test_house_rule_1_a_record_that_takes_nobody_just_now_isnt_one_that_refused_a_value(world):
    asked = world.ready()
    with world.takes_nobody():
        switched = world.switch(asked)
        confirmed = world.rotation.confirm(SECRET)

    assert switched.outcome is confirmed.outcome is Outcome.COULDNT_CHECK
    assert world.switch(asked).outcome is Outcome.DONE
    assert world.rotation.confirm(SECRET).outcome is Outcome.DONE


def test_house_rule_1_a_record_that_takes_the_role_again_before_the_next_ask_is_healthy(world):
    answers, signs_in = [Answer.FAILED], world.signs_in
    world.rotation._signs_in = lambda value: answers.pop() if answers else signs_in(value)

    assert world.rotation.confirm(SECRET).outcome is Outcome.COULDNT_CHECK
    assert world.rotation.confirm(SECRET).outcome is Outcome.DONE


def test_house_rule_1_the_check_shows_the_landlord_can_change_it_before_any_switch(world):
    temporary, _ = world.made()
    world.landlord.answer = REFUSED
    answer = world.rotation.check(WORK, SECRET, temporary)
    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.PLACE_REFUSED)
    assert world.signs_in(world.old) is Answer.PASSED


@pytest.mark.parametrize("step", ["delete", "delete_kept"])
def test_house_rule_1_nothing_set_aside_is_deleted_until_the_secrets_value_opens_it(world, step):
    temporary, _, kept, _ = world.ready()
    world.vault.main[SECRET] = SecretValue("made-up-wrong-value")
    named = temporary if step == "delete" else kept
    answer = getattr(world.rotation, step)(WORK, SECRET, named)

    assert answer.outcome is Outcome.COULDNT_CHECK
    assert len(world.vault.temporaries) == 2


def test_house_rule_1_a_new_value_is_one_the_servers_kit_takes():
    first, second = new_password().reveal(), new_password().reveal()
    assert first != second
    assert first.isalnum() and 20 <= len(first) <= 200
