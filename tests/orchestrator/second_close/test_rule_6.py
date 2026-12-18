"""Rule 6, D-151, and D-153: the second close is Watch and report's account, and that stage gets no
second line. It names each round branch SDS left: one whose head moved, one whose delete couldn't
check, one never asked, and one whose reply can't be read; or it says no round branch was left. A
branch deleted, or already gone, isn't named."""

from dataclasses import replace

import pytest

from sds.intake.answers import STORED
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.second_close.conftest import (
    ENDINGS,
    NONE_LEFT,
    Ending,
    ended_on_round_2,
    left,
)

# A head that isn't SDS's commit.
HEAD = "7" * 40


def closed_again(ending):
    assert ending.close() == STORED
    assert ending.watching.lines() == []
    account = ending.second().account
    assert account is not None
    return account


def test_rule_6_a_branch_whose_head_moved_and_one_never_answered_are_named_as_left():
    ending = ended_on_round_2()
    ending.watching.deletes = {round_branch(ending.flow.work_name(), 1): (BranchDelete.LEFT, HEAD)}
    ending.stop()
    account = closed_again(ending)
    assert account == left(ending.flow, 1, 2)
    assert HEAD not in account


@pytest.mark.parametrize("answer", [BranchDelete.DELETED, BranchDelete.ALREADY_GONE])
def test_rule_6_a_branch_deleted_or_already_gone_isnt_named(answer):
    ending = ended_on_round_2()
    ending.watching.deletes = {round_branch(ending.flow.work_name(), 1): (answer, None)}
    ending.stop()
    assert closed_again(ending) == left(ending.flow, 2)


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_6_a_branch_never_asked_is_named_as_left(how):
    ending = Ending(how, refusals=0)
    ending.watching.run_to(Stage.WATCH_AND_REPORT)
    ending.stop_by_hand()
    assert closed_again(ending) == left(ending.flow, 1)
    assert ending.asked == []


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_6_a_branch_whose_delete_couldnt_check_is_named_as_left(how):
    ending = Ending(how, refusals=0)
    branch = round_branch(ending.flow.work_name(), 1)
    ending.watching.deletes = {branch: (BranchDelete.COULDNT_CHECK, None)}
    with pytest.raises(StageRaisedError):
        ending.watching.run()
    ending.stop_by_hand()
    assert closed_again(ending) == left(ending.flow, 1)


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_6_a_reply_that_cant_be_read_is_read_as_left_without_raising(how):
    ending = Ending(how, refusals=0)
    deletes = ending.watching.github.script

    def unreadable(placed):
        reply = deletes(placed)
        assert reply is not None
        return replace(reply, data="not a branch delete's reply", acted_on=(), deleted=())

    ending.watching.github.script = unreadable
    with pytest.raises(StageRaisedError):
        ending.watching.run()
    ending.stop_by_hand()
    assert closed_again(ending) == left(ending.flow, 1)


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_6_with_every_branch_deleted_it_says_none_was_left(how):
    ending = Ending(how, refusals=0)
    flow = ending.flow
    ending.watching.run_to(Stage.WATCH_AND_REPORT)
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    ending.stop_by_hand()
    assert closed_again(ending) == NONE_LEFT
