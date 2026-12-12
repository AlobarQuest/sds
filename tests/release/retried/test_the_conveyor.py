"""On the conveyor, Release after the Warden's retry asks the write again under a new call name, in
the same round, and reads that call's reply as it reads the first's."""

import pytest

from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import NO_RELEASE_PARTS, StepKind
from sds.orchestrator.entries import Moved, Outcome, StageLine, Stuck
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from sds.release.stage import MOVED_LINE, PUT
from tests.release.conftest import ANSWERS
from tests.release.retried.conftest import after_retry


def test_release_asks_the_write_again_under_the_retrys_name(retrying):
    flow = retrying.retry()
    assert flow.step().kind is StepKind.RAN
    assert [call.name for call in retrying.calls()] == [PUT, after_retry(1)]
    assert flow.step().kind is StepKind.REPLIED
    assert [placed.call.name for placed in flow.module.placed] == [PUT, after_retry(1)]


def test_the_retry_is_in_the_same_round(retrying):
    flow = retrying.retry()
    moves = flow.of(Moved)
    flow.step()
    flow.step()
    assert flow.of(Moved) == moves
    assert {call.round for call in retrying.calls()} == {1}


def test_githubs_own_refusal_again_is_stuck_on_the_retrys_call(retrying):
    flow = retrying.retry()
    flow.step()
    flow.step()
    assert flow.step().kind is StepKind.STUCK
    assert [stuck.call_name for stuck in flow.of(Stuck)] == [PUT, after_retry(1)]
    assert retrying.place().stuck == flow.of(Stuck)[-1]


def test_a_second_retry_has_a_name_of_its_own(retrying):
    flow = retrying.retry()
    flow.step()
    flow.step()
    flow.step()
    retrying.retry()
    assert flow.step().kind is StepKind.RAN
    assert [call.name for call in retrying.calls()] == [PUT, after_retry(1), after_retry(2)]


def test_a_retrys_couldnt_check_is_asked_again_under_its_own_tries(retrying):
    retrying.answers[after_retry(1)] = ANSWERS["couldn't check"]
    flow = retrying.retry()
    flow.step()
    flow.step()
    assert flow.step().kind is StepKind.RAN
    assert retrying.calls()[-1].name == try_name(after_retry(1), 2)


def test_a_moved_branch_after_the_retry_gives_the_failed_line(retrying):
    retrying.answers[after_retry(1)] = ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"]
    flow = retrying.retry()
    flow.step()
    flow.step()
    assert flow.step().kind is StepKind.RAN
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE]
    assert (line.round, line.outcome, line.line) == (1, Outcome.FAILED, MOVED_LINE)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.MAKE, 2)


@pytest.mark.parametrize("answer", ["done", "already there"])
def test_a_merge_that_landed_after_the_retry_is_refused_with_no_reader(retrying, answer):
    retrying.answers[after_retry(1)] = ANSWERS[answer]
    flow = retrying.retry()
    flow.step()
    flow.step()
    flow.release_parts = None
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_RELEASE_PARTS)
