"""The migrations' runs on the conveyor: the conveyor passes in the member's footprint Make part at
Release for a candidate that names a database, each run goes to the secret store module one a step,
exit code 0 goes on to the deploy and the done line, and a run that exits otherwise gives the work
out as stuck, with nothing deployed."""

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.release.deploy import DEPLOY, HEAD, READ, RUNNING
from sds.release.health_before import HEALTH
from sds.release.stage import PUT
from tests.release.after_the_merge.migrate.conftest import (
    FIRST,
    HEAD_AGAIN,
    REFUSED_RUN,
    RUN_FIRST,
    RUN_SECOND,
    SECOND,
    Migrating,
    exited,
    the_run,
)
from tests.release.conftest import COMMIT


def test_exit_0_on_each_database_goes_on_to_the_deploy_and_the_done_line():
    migrating = Migrating()
    flow = migrating.steps_to(READ)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    assert migrating.names() == [
        HEALTH,
        PUT,
        HEAD,
        RUN_FIRST,
        RUN_SECOND,
        HEAD_AGAIN,
        DEPLOY,
        READ,
    ]
    assert migrating.runs_placed() == [the_run(FIRST), the_run(SECOND)]
    assert {called.call.module for called in migrating.calls() if "run of" in called.call.name} == {
        SECRET_STORE
    }
    [line] = migrating.release_lines()
    assert (line.outcome, line.line) == (Outcome.DONE, f"the candidate's commit {COMMIT} {RUNNING}")
    assert migrating.make_reader.asked


def test_a_non_zero_exit_is_stuck_on_its_run_with_nothing_deployed():
    migrating = Migrating()
    migrating.answers = {RUN_SECOND: exited(1)}
    flow = migrating.steps_to(RUN_SECOND)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    [stuck] = migrating.stuck()
    assert stuck.call_name == RUN_SECOND
    assert DEPLOY not in migrating.names()


def test_a_refused_run_is_stuck_on_its_run_with_nothing_deployed():
    migrating = Migrating()
    migrating.answers = {RUN_FIRST: REFUSED_RUN}
    flow = migrating.steps_to(RUN_FIRST)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    assert [stuck.call_name for stuck in migrating.stuck()] == [RUN_FIRST]
    assert migrating.names()[-1] == RUN_FIRST
