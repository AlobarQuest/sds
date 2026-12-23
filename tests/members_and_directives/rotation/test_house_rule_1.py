"""House rule 1, end to end: an exposed secret SDS makes for itself is rotated at once. The fact
starts the work at Intake; Propose's version is the module's, and its line tells the client (rule
24); Decide approves it under the house rule, a machine's approval (rule 31); Make, Verify, Release,
and Watch and report rotate Change Manager's credential in place, checked at once (rule 16). A
failed check puts the old value back and the work goes round again (house rule 6)."""

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL_KEPT as KEPT
from sds.identity_and_secrets.rotation_call import Step
from sds.intake.answers import Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedByCheck, Outcome, Proposed, Stuck, WhyRotate
from sds.orchestrator.kind_of_work import (
    APPROVED_BY,
    THE_CLIENT_IS_TOLD,
    WHY_RELEASE_FAILED,
    Approval,
    TheClientIsTold,
    WhyReleaseFailed,
)
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, SECRET


def test_house_rule_1_an_exposed_secret_is_rotated_in_place(exposed):
    world = exposed.world

    assert exposed.run().kind is StepKind.FINISHED

    assert world.change_manager.placed == NEW
    assert world.vault.main[SECRET] == NEW
    assert world.vault.temporaries == {}
    assert world.instance.accepted.opens(NEW) and not world.instance.accepted.opens(OLD)
    assert [
        exposed.line_at(stage).outcome
        for stage in (Stage.MAKE, Stage.VERIFY, Stage.RELEASE, Stage.WATCH_AND_REPORT)
    ] == [Outcome.DONE] * 4
    assert exposed.of(AcceptedByCheck)


def test_house_rule_1_release_swaps_the_two_values_and_its_done_line_says_so(exposed):
    world = exposed.world

    exposed.run_to(Stage.WATCH_AND_REPORT)

    release = exposed.line_at(Stage.RELEASE)
    assert release.outcome is Outcome.DONE
    assert "the temporary secret holds the old one" in release.line
    held = {name: value for _, name, value in world.vault.temporaries.values()}
    assert (world.vault.main[SECRET], held) == (NEW, {SECRET: OLD, KEPT: OLD})


def test_house_rule_1_decide_approves_it_as_the_house_rules_and_the_client_is_told(exposed):
    exposed.run()

    decide = exposed.line_at(Stage.DECIDE)
    assert APPROVED_BY.read(decide.facts) is Approval.A_HOUSE_RULE
    assert "house rule 1" in decide.line
    told = THE_CLIENT_IS_TOLD.read(exposed.line_at(Stage.PROPOSE).facts)
    assert told is TheClientIsTold.THE_SECRET_IS_EXPOSED
    [proposed] = exposed.of(Proposed)
    assert proposed.by.kind.value == "a module"
    assert proposed.version.member is None
    assert proposed.version.may_touch.items == ((ItemKind.SECRET, SECRET),)


def test_house_rule_1_a_failed_check_puts_the_old_value_back_and_goes_round_again(exposed):
    world = exposed.world
    world.change_manager.healthy = Answer.FAILED

    exposed.run()

    release = exposed.line_at(Stage.RELEASE)
    assert release.outcome is Outcome.FAILED
    assert WHY_RELEASE_FAILED.read(release.facts) is WhyReleaseFailed.THE_OLD_VALUE_IS_BACK
    assert (Stage.MAKE, 2) in exposed.visits()
    assert world.change_manager.placed == OLD
    assert world.vault.main[SECRET] == OLD
    assert world.instance.accepted.opens(OLD) and not world.instance.accepted.opens(NEW)


def test_house_rule_1_a_refused_place_fails_the_round_and_changes_nothing(exposed):
    world = exposed.world
    world.change_manager.refuse.add(NEW.reveal())

    exposed.run()

    release = exposed.line_at(Stage.RELEASE)
    assert release.outcome is Outcome.FAILED
    assert "refused to place" in release.line
    assert world.change_manager.placed == OLD
    assert world.vault.main[SECRET] == OLD


def test_house_rule_1_an_old_value_not_put_back_comes_to_the_warden(exposed):
    world = exposed.world
    world.change_manager.healthy = Answer.FAILED
    world.change_manager.refuse.add(OLD.reveal())

    assert exposed.run().kind is StepKind.STUCK

    [stuck] = exposed.of(Stuck)
    assert stuck.stage is Stage.RELEASE


def test_house_rule_1_couldnt_check_at_the_switch_is_never_passed(exposed):
    world = exposed.world
    world.instance.broken = None
    world.change_manager.healthy = Answer.COULDNT_CHECK

    exposed.run()

    release = exposed.line_at(Stage.RELEASE)
    assert release.outcome is Outcome.FAILED
    assert "couldn't be checked" in release.line
    assert world.vault.main[SECRET] == OLD


def test_house_rule_1_the_same_fact_again_starts_no_second_work(flow):
    first = flow.report(WhyRotate.EXPOSED)
    again = flow.report(WhyRotate.EXPOSED)

    assert first.taken is again.taken is Taken.STORED
    assert first.work == again.work


def test_house_rule_1_a_second_exposure_before_the_switch_finds_the_open_rotation(flow):
    first = flow.report(WhyRotate.EXPOSED, fact="found in a made-up log")
    second = flow.report(WhyRotate.EXPOSED, fact="found in another made-up log")

    assert (second.taken, second.work) == (Taken.STORED, first.work)
    assert flow.record.works() == (first.work,)


def test_house_rule_1_a_second_exposure_from_the_switch_on_is_reported_again(exposed):
    exposed.step_until(lambda: exposed.asked_for(Step.SWITCH))
    work = exposed.work
    second = exposed.report(WhyRotate.EXPOSED, fact="found in another made-up log")

    assert second.taken is Taken.COULDNT_CHECK
    assert "reported again" in second.reason
    assert exposed.record.works() == (work,)


def test_house_rule_1_the_old_value_is_kept_aside_before_the_swap_and_deleted_after(exposed):
    world = exposed.world

    assert exposed.run().kind is StepKind.FINISHED

    # Make's temporary, then Release's copy of the old value: Watch and report deletes both.
    assert (world.vault.asked.count("create"), world.vault.asked.count("delete")) == (2, 2)
    assert world.vault.temporaries == {}
    watch = exposed.line_at(Stage.WATCH_AND_REPORT).line
    assert watch.count("is deleted") == 2
