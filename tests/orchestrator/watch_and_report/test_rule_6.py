"""Rule 6 and D-148 on the conveyor: every ending moves the work to Watch and report, whose own
stage runs and gives exactly one line, and the work finishes. Work that reached Make gets a line
naming each round branch and what happened to it; work that never did gets "nothing was
needed"."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import HEALTHY
from sds.watch_and_report.stage import NOTHING_LINE
from tests.orchestrator.not_accepted.conftest import not_accepted
from tests.orchestrator.nothing_left.conftest import nothing_left_in
from tests.orchestrator.propose.fact.conftest import FactFlow, LimitsReader, below, with_dependency
from tests.orchestrator.watch_and_report.conftest import (
    COMMIT,
    EARLIER_COMMIT,
    OTHER,
    Watching,
    ends_out_of_date,
)


def deployed():
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    return watching


def not_deployed():
    return Watching()


def not_accepted_by_the_client():
    watching = Watching()
    watching.at_verify = lambda: not_accepted(watching.flow)
    return watching


def out_of_date():
    watching = Watching()
    ends_out_of_date(watching.flow)
    return watching


def nothing_left():
    watching = Watching(commits={1: EARLIER_COMMIT})
    nothing_left_in(watching.flow, Door.SOMEONE_ASKED)
    return watching


REACHED_MAKE = {
    "Release done, with a deploy": (deployed, 1),
    "Release done, with no deploy": (not_deployed, 1),
    "the client didn't accept the round": (not_accepted_by_the_client, 1),
    "the proposal is out of date": (out_of_date, 1),
    "a rebuild with nothing left to change": (nothing_left, 2),
}


def deleted(flow, round):
    return f"the round branch {round_branch(flow.work_name(), round)} was deleted"


@pytest.mark.parametrize(("ending", "round"), REACHED_MAKE.values(), ids=REACHED_MAKE.keys())
def test_rule_6_an_ending_that_reached_make_names_its_branch_in_watch_and_reports_one_line(
    ending, round
):
    watching = ending()
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert (line.round, line.outcome, line.by) == (round, Outcome.DONE, watching.flow.instance)
    assert line.line.split("; ")[0] == deleted(watching.flow, 1)
    assert watching.flow.step().kind is StepKind.FINISHED


def test_rule_6_an_app_release_deployed_says_it_still_reports_the_merged_commit():
    watching = deployed()
    watching.run()
    [line] = watching.lines()
    assert line.line == (
        f"{deleted(watching.flow, 1)}; the app still reports the merged commit {COMMIT}; {HEALTHY}"
    )


def test_rule_6_each_round_branch_is_named_deleted_or_left():
    watching = Watching(commits={1: EARLIER_COMMIT, 2: COMMIT})
    flow = watching.flow
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.FAILED if given.round == 1 else Outcome.DONE, "checked"
    )
    branch = round_branch(flow.work_name(), 1)
    watching.deletes = {branch: (BranchDelete.LEFT, OTHER)}
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert line.line == (
        f"the round branch {branch} was left, since its head is {OTHER}, "
        f"not SDS's commit {EARLIER_COMMIT}; {deleted(flow, 2)}"
    )


def test_rule_6_a_refusal_at_decide_gets_watch_and_reports_own_nothing_was_needed():
    watching = Watching(commits={})
    watching.flow.stages[Stage.DECIDE].always(Outcome.NOTHING_NEEDED)
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
    assert watching.calls() == []


def test_rule_6_the_version_limit_gets_watch_and_reports_own_nothing_was_needed():
    flow = FactFlow()
    flow.join_watch_and_report()
    with_dependency(flow)
    flow.version_limits = LimitsReader(below("8.0.0"))
    assert flow.run().kind is StepKind.FINISHED
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.WATCH_AND_REPORT]
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
