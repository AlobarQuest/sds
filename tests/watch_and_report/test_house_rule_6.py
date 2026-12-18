"""House rule 6: work that fails leaves the member as it was (D-148).

On the conveyor, with Watch and report's own stage joined, for every way work ends without a
release: refused at Decide, a failed round, the client not accepting, a moved base, the Warden's
close, and the client's cancel. Once the work finishes, every round branch SDS wrote was deleted,
and nothing else of the member was acted on: no merge, no deploy. A round branch whose head someone
else moved isn't SDS's commit any more, so it's left as they made it."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Made, Outcome, Replied
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import ENDED_AT, ENDED_AT_IDS, ended_at
from tests.orchestrator.not_accepted.conftest import not_accepted
from tests.orchestrator.watch_and_report.conftest import (
    COMMIT,
    EARLIER_COMMIT,
    OTHER,
    Watching,
    ends_out_of_date,
)


def refused_at_decide():
    watching = Watching(commits={})
    watching.flow.stages[Stage.DECIDE].always(Outcome.NOTHING_NEEDED)
    return watching


def a_failed_round_then_not_accepted():
    watching = Watching(commits={1: EARLIER_COMMIT, 2: COMMIT})
    watching.flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.FAILED if given.round == 1 else Outcome.DONE, "checked"
    )
    watching.at_verify = lambda: not_accepted(watching.flow)
    return watching


def a_moved_base():
    watching = Watching()
    ends_out_of_date(watching.flow)
    return watching


ENDINGS = {
    "refused at Decide": refused_at_decide,
    "a failed round, then the client didn't accept": a_failed_round_then_not_accepted,
    "the proposal is out of date": a_moved_base,
    **{
        name: lambda stage=stage, how=how: ended_at(stage, how)
        for (stage, how), name in zip(ENDED_AT, ENDED_AT_IDS, strict=True)
    },
}


def _written(flow):
    """The round branches SDS wrote: one for each round whose `Made` holds a commit."""
    return {
        round_branch(flow.work_name(), made.round)
        for made in flow.of(Made)
        if made.candidate.commit is not None
    }


def _replies(flow):
    return [entry.reply for entry in flow.of(Replied)]


@pytest.mark.parametrize("ending", ENDINGS.values(), ids=ENDINGS.keys())
def test_house_rule_6_work_that_fails_deletes_its_branches_and_acts_on_nothing_else(ending):
    watching = ending()
    flow = watching.flow

    assert watching.run().kind is StepKind.FINISHED

    written = _written(flow)
    deleted = {branch for reply in _replies(flow) for branch in reply.deleted}
    acted_on = {each for reply in _replies(flow) for each in reply.acted_on}
    assert deleted == written
    assert acted_on <= written


def test_house_rule_6_a_round_branch_someone_else_moved_is_left():
    watching = Watching()
    flow = watching.flow
    ends_out_of_date(flow)
    watching.deletes = {round_branch(flow.work_name(), 1): (BranchDelete.LEFT, OTHER)}

    assert watching.run().kind is StepKind.FINISHED

    assert all(reply.deleted == () and reply.acted_on == () for reply in _replies(flow))
