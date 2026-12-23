"""A rotation's temporary secret that's gone at the switch is a failed round, which Make repeats
with a new value under the budget. The record says the old value is back only once Change Manager
was checked to hold it; when it can't be put back, the work is stuck, so it comes to the Warden, and
the instance goes on taking both known values."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.rotation_call import Step, Why
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Outcome, StageLine, Stuck
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, WhyReleaseFailed
from sds.orchestrator.stages import Stage
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, SECRET


def lose_the_temporary(flow):
    held = flow.world.vault.temporaries
    for each in [each for each, (_, name, _) in held.items() if name == SECRET]:
        del held[each]


def placed_and_not_written(flow, write="write"):
    """The switch placed the new value, and the store took no write, in each of its tries."""
    place = flow.world.change_manager.place

    def then_no_writes(container, name, value):
        flow.world.vault.fail.add(write)
        return place(container, name, value)

    flow.world.rotation._place = then_no_writes
    with pytest.raises(StageRaisedError):
        flow.run()
    flow.world.rotation._place = place
    flow.world.vault.fail.clear()
    assert flow.world.change_manager.placed == NEW


def release(flow, round=1):
    return [
        each for each in flow.of(StageLine) if (each.stage, each.round) == (Stage.RELEASE, round)
    ]


@pytest.mark.parametrize("write", ["write", "write temporary"])
def test_one_lost_after_the_new_value_was_placed_puts_the_old_one_back(exposed, retried, write):
    placed_and_not_written(exposed, write)
    lose_the_temporary(exposed)
    retried(exposed)

    exposed.step_until(lambda: release(exposed))

    [line] = release(exposed)
    assert line.outcome is Outcome.FAILED
    assert WHY_RELEASE_FAILED.read(line.facts) is WhyReleaseFailed.THE_OLD_VALUE_IS_BACK
    world = exposed.world
    assert world.change_manager.placed == world.vault.main[SECRET] == OLD
    assert world.instance.accepted.opens(OLD) and not world.instance.accepted.opens(NEW)
    assert exposed.run().kind is StepKind.FINISHED
    assert world.change_manager.placed == world.vault.main[SECRET] == NEW


def test_one_lost_before_the_switch_is_a_failed_round(exposed):
    exposed.step_until(lambda: exposed.asked_for(Step.SWITCH))
    lose_the_temporary(exposed)

    assert exposed.run().kind is StepKind.FINISHED

    [line] = release(exposed)
    assert line.outcome is Outcome.FAILED
    assert Why.NO_TEMPORARY_VALUE.value in line.line
    assert (Stage.MAKE, 2) in exposed.visits()


def test_one_lost_before_the_old_value_is_kept_is_a_failed_round(exposed):
    exposed.run_to(Stage.RELEASE)
    lose_the_temporary(exposed)

    assert exposed.run().kind is StepKind.FINISHED

    assert release(exposed)[0].outcome is Outcome.FAILED
    assert (Stage.MAKE, 2) in exposed.visits()


def test_one_lost_in_a_later_round_with_change_managers_file_gone_too_finishes(exposed):
    """The put-back places nothing once a switch was asked for, so the switch places it."""
    exposed.step_until(lambda: exposed.asked_for(Step.SWITCH))
    lose_the_temporary(exposed)
    exposed.step_until(lambda: (Stage.RELEASE, 2) in exposed.visits())
    lose_the_temporary(exposed)
    exposed.world.change_manager.placed = None

    assert exposed.run().kind is StepKind.FINISHED

    assert (Stage.MAKE, 3) in exposed.visits()
    assert exposed.world.change_manager.placed == exposed.world.vault.main[SECRET] == NEW


def test_one_lost_in_every_round_stops_at_the_limit_on_rounds(exposed):
    for _ in range(200):
        if exposed.step().kind is StepKind.STOPPED:
            break
        if exposed.visits() and exposed.stands.stage is Stage.RELEASE:
            lose_the_temporary(exposed)

    assert exposed.stands.stopped is not None
    rounds = {round for stage, round in exposed.visits() if stage is Stage.MAKE}
    assert len(rounds) == exposed.budget.attempts
    assert exposed.world.change_manager.placed == OLD


@pytest.mark.parametrize("trouble", ["the place is refused", "the check fails", "couldn't check"])
def test_an_old_value_not_known_to_be_back_is_stuck_and_both_stay_listed(exposed, retried, trouble):
    world = exposed.world
    placed_and_not_written(exposed)
    lose_the_temporary(exposed)
    retried(exposed)
    if trouble == "the place is refused":
        world.change_manager.refuse.add(OLD.reveal())
    elif trouble == "the check fails":
        world.change_manager.takes = False
    else:
        world.instance.broken = Answer.COULDNT_CHECK

    assert exposed.run().kind is StepKind.STUCK

    assert release(exposed) == []
    [stuck] = exposed.of(Stuck)
    assert stuck.stage is Stage.RELEASE
    assert world.instance.accepted.opens(OLD) and world.instance.accepted.opens(NEW)
