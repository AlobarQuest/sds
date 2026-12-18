"""A rotation's steps, besides rule 16's checks at the switch: what each gives, and what each leaves
when the store or the landlord doesn't do its part."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL_KEPT as KEPT_NAME
from sds.identity_and_secrets.rotation_call import Outcome, Why
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, SECRET, WORK, made, switched


def test_make_holds_the_new_value_in_a_temporary_secret_and_changes_nothing_live(world):
    temporary = made(world)

    assert world.vault.temporaries[temporary] == (WORK, SECRET, NEW)
    assert world.vault.main[SECRET] == OLD
    assert world.change_manager.places == []
    assert not world.instance.accepted.opens(NEW)


def test_make_asked_again_finds_the_same_temporary_secret(world):
    assert made(world) == made(world)
    assert len(world.vault.temporaries) == 1


@pytest.mark.parametrize(
    ("trouble", "outcome"), [("refuse", Outcome.REFUSED), ("fail", Outcome.COULDNT_CHECK)]
)
def test_make_gives_the_stores_refusal_or_couldnt_check(world, trouble, outcome):
    getattr(world.vault, trouble).add("create")

    answer = world.rotation.make(WORK, SECRET)

    assert (answer.outcome, answer.temporary) == (outcome, None)


def test_a_secret_sds_doesnt_rotate_is_refused_before_the_store_is_asked(world):
    with pytest.raises(ValueError, match="rotates only"):
        world.rotation.make(WORK, "database_password")
    assert world.vault.asked == []


def test_check_passes_and_the_instance_takes_both_values(world):
    temporary = made(world)

    answer = world.rotation.check(WORK, SECRET, temporary)

    assert answer.outcome is Outcome.DONE
    assert world.instance.accepted.opens(OLD) and world.instance.accepted.opens(NEW)
    assert world.vault.main[SECRET] == OLD
    assert world.change_manager.placed == OLD


@pytest.mark.parametrize(
    ("break_it", "why"),
    [
        (lambda world, temporary: world.vault.refuse.add("write"), Why.CANT_CHANGE),
        (
            lambda world, temporary: world.vault.temporaries.update(
                {temporary: (WORK, SECRET, OLD)}
            ),
            Why.THE_SAME_VALUE,
        ),
        (lambda world, temporary: world.vault.temporaries.clear(), Why.NO_TEMPORARY_VALUE),
        (lambda world, temporary: world.vault.main.clear(), Why.NO_MAIN_VALUE),
    ],
)
def test_check_fails_when_the_switch_cant_go_ahead(world, break_it, why):
    temporary = made(world)
    break_it(world, temporary)

    answer = world.rotation.check(WORK, SECRET, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, why)


def test_check_couldnt_check_is_never_passed(world):
    temporary = made(world)
    world.instance.broken = Answer.COULDNT_CHECK

    answer = world.rotation.check(WORK, SECRET, temporary)

    assert (answer.outcome, answer.why) == (Outcome.COULDNT_CHECK, Why.PATHS_COULDNT_CHECK)


def test_a_refused_place_fails_and_changes_nothing(world):
    temporary = made(world)
    world.change_manager.refuse.add(NEW.reveal())

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.PLACE_REFUSED)
    assert world.change_manager.placed == OLD
    assert world.instance.accepted.opens(OLD) and not world.instance.accepted.opens(NEW)
    assert world.vault.main[SECRET] == OLD


def test_a_place_that_couldnt_check_puts_the_old_value_back(world):
    temporary = made(world)
    world.change_manager.fail.add(NEW.reveal())

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.PLACE_COULDNT_CHECK)
    assert world.change_manager.places == [NEW, OLD]
    assert world.change_manager.placed == OLD


def test_a_store_that_couldnt_be_read_switches_nothing(world):
    temporary = made(world)
    world.vault.fail.add("read")

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.COULDNT_CHECK, Why.STORE_COULDNT_CHECK)
    assert world.change_manager.places == []


def held(world, temporary):
    """The main secret's value and the temporary secret's."""
    return world.vault.main[SECRET], world.vault.temporaries[temporary][2]


def test_a_switch_swaps_the_two_values(world):
    temporary = made(world)

    answer = switched(world, temporary)

    assert answer.outcome is Outcome.DONE
    assert held(world, temporary) == (NEW, OLD)


def test_a_secret_that_didnt_take_the_new_value_is_asked_again_and_then_swapped(world):
    temporary = made(world)
    world.vault.fail.add("write")

    first = switched(world, temporary)
    assert (first.outcome, first.why) == (Outcome.COULDNT_CHECK, Why.MAIN_NOT_WRITTEN)
    assert held(world, temporary) == (OLD, NEW)
    world.vault.fail.clear()

    assert switched(world, temporary).outcome is Outcome.DONE
    assert held(world, temporary) == (NEW, OLD)
    assert OLD not in world.change_manager.places


def test_a_temporary_that_didnt_take_the_old_value_puts_the_secret_back_and_is_asked_again(world):
    temporary = made(world)
    world.vault.fail.add("write temporary")

    first = switched(world, temporary)
    assert (first.outcome, first.why) == (Outcome.COULDNT_CHECK, Why.TEMPORARY_NOT_WRITTEN)
    assert held(world, temporary) == (OLD, NEW)
    world.vault.fail.clear()

    assert switched(world, temporary).outcome is Outcome.DONE
    assert held(world, temporary) == (NEW, OLD)
    assert OLD not in world.change_manager.places


@pytest.mark.parametrize("lost", ["write", "write temporary"])
def test_a_write_that_landed_but_couldnt_check_is_read_back_and_the_swap_goes_on(world, lost):
    temporary = made(world)
    world.vault.lose.add(lost)

    assert switched(world, temporary).outcome is Outcome.DONE
    assert held(world, temporary) == (NEW, OLD)


def test_a_switch_asked_again_after_the_swap_is_done_and_never_switches_back(world):
    temporary = made(world)
    switched(world, temporary)

    again = switched(world, temporary)

    assert again.outcome is Outcome.DONE
    assert held(world, temporary) == (NEW, OLD)
    assert world.change_manager.places == [NEW]
    assert world.instance.accepted.opens(NEW) and not world.instance.accepted.opens(OLD)


@pytest.mark.parametrize("values", [(NEW, NEW), (OLD, OLD)])
def test_a_store_that_doesnt_hold_both_values_is_not_put_back_and_places_nothing(world, values):
    temporary = made(world)
    world.vault.main[SECRET] = values[0]
    world.vault.temporaries[temporary] = (WORK, SECRET, values[1])

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)
    assert world.change_manager.places == []


@pytest.mark.parametrize(
    ("health", "expected"),
    [
        (Answer.PASSED, (Outcome.DONE, None)),
        (Answer.FAILED, (Outcome.FAILED, Why.NOT_HEALTHY)),
        (Answer.COULDNT_CHECK, (Outcome.COULDNT_CHECK, Why.HEALTH_COULDNT_CHECK)),
    ],
)
def test_confirm_reads_change_managers_health(world, health, expected):
    world.change_manager.healthy = health

    answer = world.rotation.confirm(SECRET)

    assert (answer.outcome, answer.why) == expected


def test_delete_lists_the_secrets_value_alone_then_deletes_the_temporary(world):
    temporary = made(world)
    world.rotation.check(WORK, SECRET, temporary)

    answer = world.rotation.delete(WORK, SECRET, temporary)

    assert answer.outcome is Outcome.DONE
    assert temporary not in world.vault.temporaries
    assert world.instance.accepted.opens(OLD) and not world.instance.accepted.opens(NEW)


def test_a_temporary_already_gone_is_done(world):
    temporary = made(world)
    world.rotation.delete(WORK, SECRET, temporary)

    assert world.rotation.delete(WORK, SECRET, temporary).outcome is Outcome.DONE


def test_a_refused_delete_is_refused(world):
    temporary = made(world)
    world.vault.refuse.add("delete")

    answer = world.rotation.delete(WORK, SECRET, temporary)

    assert (answer.outcome, answer.why) == (Outcome.REFUSED, Why.STORE_REFUSED)
    assert temporary in world.vault.temporaries


def test_no_answer_holds_a_value(world):
    temporary = made(world)
    answers = [
        world.rotation.check(WORK, SECRET, temporary),
        switched(world, temporary),
        world.rotation.delete(WORK, SECRET, temporary),
    ]

    for answer in answers:
        assert NEW.reveal() not in repr(answer) and OLD.reveal() not in repr(answer)


def test_a_refused_place_after_a_switch_that_didnt_write_the_secret_puts_the_old_value_back(world):
    temporary = made(world)
    world.vault.fail.add("write")
    switched(world, temporary)
    world.vault.fail.clear()
    world.change_manager.refuse.add(NEW.reveal())

    answer = switched(world, temporary)

    assert (answer.outcome, answer.why) == (Outcome.FAILED, Why.PLACE_REFUSED)
    assert world.change_manager.placed == OLD
    assert world.instance.accepted.opens(OLD) and not world.instance.accepted.opens(NEW)


class Crash(BaseException):
    """The instance stopped: the write landed, and nothing after it ran. Not an `Exception`, so
    the store's read of an answer doesn't take it as couldn't check."""


def crash_after(world, write):
    landed = getattr(world.vault, write)

    def lands_then_crashes(*given):
        landed(*given)
        raise Crash

    setattr(world.vault, write, lands_then_crashes)
    return landed


@pytest.mark.parametrize("write", ["write_value", "write_temporary"])
def test_a_crash_after_either_of_the_swaps_writes_is_finished_by_a_retry(world, write):
    temporary = made(world)
    kept = world.rotation.keep(WORK, SECRET, temporary, NEW.fingerprint)
    assert (kept.outcome, kept.new, kept.old) == (Outcome.DONE, NEW.fingerprint, OLD.fingerprint)
    landed = crash_after(world, write)
    with pytest.raises(Crash):
        world.rotation.switch(WORK, SECRET, temporary, NEW.fingerprint, kept.kept, kept.old)
    setattr(world.vault, write, landed)

    again = world.rotation.switch(WORK, SECRET, temporary, NEW.fingerprint, kept.kept, kept.old)

    assert again.outcome is Outcome.DONE
    assert held(world, temporary) == (NEW, OLD)
    assert world.vault.temporaries[kept.kept][2] == OLD


def test_the_copy_of_the_old_value_is_deleted_by_its_own_step(world):
    temporary = made(world)
    kept = world.rotation.keep(WORK, SECRET, temporary, NEW.fingerprint)

    assert world.rotation.delete_kept(WORK, SECRET, kept.kept).outcome is Outcome.DONE
    assert kept.kept not in world.vault.temporaries


def test_a_copy_that_isnt_the_old_value_kept_doesnt_finish_the_swap(world):
    temporary = made(world)
    kept = world.rotation.keep(WORK, SECRET, temporary, NEW.fingerprint)
    landed = crash_after(world, "write_value")
    with pytest.raises(Crash):
        world.rotation.switch(WORK, SECRET, temporary, NEW.fingerprint, kept.kept, kept.old)
    world.vault.write_value = landed
    world.vault.temporaries[kept.kept] = (WORK, KEPT_NAME, SecretValue("made-up-other-value"))

    again = world.rotation.switch(WORK, SECRET, temporary, NEW.fingerprint, kept.kept, kept.old)

    assert (again.outcome, again.why) == (Outcome.NOT_PUT_BACK, Why.A_VALUE_KEPT_NOWHERE)
