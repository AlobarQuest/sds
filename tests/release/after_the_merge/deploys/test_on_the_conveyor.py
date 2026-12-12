"""An app that deploys, on the conveyor: one call a step, the health read, the write, the head read,
the deploy, then reads of the running commit, each to its own module's station. No call name
repeats in the round, and the write stays merged throughout."""

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.health import call as health
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.release.deploy import DEPLOY, HEAD, READ, RUNNING
from sds.release.health_before import HEALTH
from sds.release.stage import PUT, merged_in_this_round
from tests.release.after_the_merge.deploys.conftest import (
    HEADS,
    REFUSED,
    Deploying,
    read_name,
    reported,
)
from tests.release.conftest import COMMIT, TIP


def test_each_call_goes_to_its_own_module_one_a_step_then_the_done_line():
    deploying = Deploying()
    flow = deploying.steps_to(PUT)
    kinds = [flow.step().kind for _ in range(7)]
    assert kinds == [StepKind.REPLIED, *[StepKind.RAN, StepKind.REPLIED] * 3]
    assert [(called.call.name, called.call.module) for called in deploying.calls()] == [
        (HEALTH, health.MODULE),
        (PUT, GITHUB),
        (HEAD, GITHUB),
        (DEPLOY, SECRET_STORE),
        (READ, RUNNING_COMMIT),
    ]
    assert flow.step().kind is StepKind.RAN
    [line] = deploying.release_lines()
    assert (line.outcome, line.line) == (Outcome.DONE, f"the candidate's commit {COMMIT} {RUNNING}")
    assert flow.step().kind is StepKind.MOVED


def test_each_station_is_asked_once_for_one_pass():
    deploying = Deploying()
    deploying.steps_to(READ)
    deploying.flow.step()
    assert len(deploying.landlord.placed) == 1
    assert len(deploying.app.placed) == 1


def test_another_head_gives_the_work_out_as_stuck_on_the_head_reads_reply():
    deploying = Deploying()
    deploying.answers = {HEAD: HEADS["another"]}
    flow = deploying.steps_to(HEAD)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    [stuck] = deploying.stuck()
    assert stuck.call_name == HEAD
    [replied] = [reply for reply in deploying.replies() if reply.call_name == HEAD]
    assert TIP in str(replied.reply.data)
    assert deploying.release_lines() == []
    assert deploying.landlord.placed == []
    assert deploying.app.placed == []


def test_work_stuck_on_a_moved_head_stays_at_release_with_nothing_live():
    deploying = Deploying()
    deploying.answers = {HEAD: HEADS["another"]}
    flow = deploying.steps_to(HEAD)
    flow.step()
    visits = flow.visits()
    assert flow.step().kind is StepKind.STUCK
    assert flow.step().kind is StepKind.STUCK
    assert flow.visits() == visits
    assert visits[-1][0] is Stage.RELEASE
    assert deploying.release_lines() == []


def test_a_refused_deploy_gives_the_work_out_as_stuck_on_its_reply():
    deploying = Deploying()
    deploying.answers = {DEPLOY: REFUSED}
    flow = deploying.steps_to(DEPLOY)
    assert flow.step().kind is StepKind.REPLIED
    step = flow.step()
    assert step.kind is StepKind.STUCK
    [stuck] = deploying.stuck()
    assert stuck.call_name == DEPLOY
    assert deploying.release_lines() == []
    assert deploying.app.placed == []


def test_another_commit_reported_reads_again_under_new_names_with_no_tries_spent():
    deploying = Deploying()
    deploying.answers = {READ: reported(TIP), read_name(2): reported(TIP)}
    flow = deploying.steps_to(read_name(3))
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    reads = [name for name in deploying.names() if name.startswith(READ)]
    assert reads == [READ, f"{READ}, read 2", f"{READ}, read 3"]
    [line] = deploying.release_lines()
    assert line.outcome is Outcome.DONE


def test_no_name_repeats_and_the_write_stays_merged_throughout():
    deploying = Deploying()
    deploying.answers = {read_name(number): reported(TIP) for number in range(1, 8)}
    flow = deploying.steps_to(HEAD)
    while not deploying.release_lines():
        assert merged_in_this_round(deploying.given()) is True
        assert flow.step().kind in (StepKind.RAN, StepKind.REPLIED)
    names = deploying.names()
    # The health read, the write, the head read, the deploy, and eight running-commit reads.
    assert len(names) == len(set(names)) == 4 + 8
    assert merged_in_this_round(deploying.given()) is True
