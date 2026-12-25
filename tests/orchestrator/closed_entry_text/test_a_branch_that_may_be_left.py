"""The second close names each branch SDS left (D-153). A write whose reply says nothing usable, or
whose candidate the record doesn't hold yet, may have left its branch: the text says so by name, and
never that no branch was left. One whose own reply says it wrote nothing left none."""

import pytest

from sds.intake.answers import STORED
from sds.modules.github.branch_writer import revert_branch, round_branch
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Made
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import PART, WRITE, WRITE_ANSWERS, Making
from tests.orchestrator.closed_entry_text.conftest import close
from tests.orchestrator.ended_after_make.conftest import close_at
from tests.orchestrator.ended_then_stopped.conftest import stop
from tests.orchestrator.make_part.conftest import THE_MEMBER, MakingFlow, Reader, gives
from tests.orchestrator.watch_and_report.conftest import Watching

NONE_LEFT = "Watch and report left no round branch"
# The head, the spec's form, the start, the install, and the close come before the write.
BEFORE_THE_WRITE = 5


def second_account(flow):
    """What the second close says, of work closed where it stands and then stopped there."""
    close_at(flow, flow.visits()[-1][0])
    stop(flow)
    assert close(flow) == STORED
    entry = flow.of(Closed)[-1]
    assert entry.second
    return entry.account


def at_the_write():
    making = Making(MakingFlow(Reader(gives(THE_MEMBER, PART))))
    making.to_make()
    making.asked_and_replied(BEFORE_THE_WRITE)
    return making


def may_have_left(flow):
    branch = round_branch(flow.work_name(), 1)
    return f"Watch and report may have left the round branch {branch}"


def test_a_write_with_no_reply_yet_may_have_left_its_branch():
    making = at_the_write()
    assert making.flow.step().kind is StepKind.RAN
    assert second_account(making.flow) == may_have_left(making.flow)


@pytest.mark.parametrize("answer", ["couldn't check", "written", "already there"])
def test_a_write_the_record_holds_no_candidate_of_may_have_left_its_branch(answer):
    making = at_the_write()
    making.writes[WRITE] = WRITE_ANSWERS[answer]
    making.asked_and_replied(1)
    assert making.flow.of(Made) == []
    assert second_account(making.flow) == may_have_left(making.flow)


@pytest.mark.parametrize(
    "answer", ["nothing to write", "unwritable", "running", "gone", "refused", "refused by GitHub"]
)
def test_a_write_that_wrote_nothing_left_no_branch(answer):
    making = at_the_write()
    making.writes[WRITE] = WRITE_ANSWERS[answer]
    making.asked_and_replied(1)
    assert second_account(making.flow) == NONE_LEFT


def test_with_no_write_asked_no_branch_was_left():
    assert second_account(at_the_write().flow) == NONE_LEFT


def test_a_rollbacks_write_with_no_reply_may_have_left_its_branch_too():
    watching = Watching(deployed=True).fails_and_goes_back()
    flow = watching.flow
    watching.reverts = [None]
    assert watching.run().kind is StepKind.CHANGE_HELD
    watching.run()
    assert len(watching.reverts_asked()) == 1
    name = flow.work_name()
    assert flow.visits()[-1][0] is Stage.WATCH_AND_REPORT
    # The round branch was deleted before the rollback.
    assert second_account(flow) == (
        f"Watch and report may have left the rollback's branch {revert_branch(name, 1)}"
    )
