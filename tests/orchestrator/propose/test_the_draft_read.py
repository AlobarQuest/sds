"""The conveyor reads Propose's draft from the stored reply, and adds one entry."""

import pytest

from sds.orchestrator.calls import ModelCall
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import (
    CameToTheWarden,
    CaseForTheWarden,
    Outcome,
    Proposed,
    Replied,
    StageLine,
    Stopped,
)
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.propose.draft import Refusal
from sds.propose.stage import DRAFT_CALL, SIZE_CHECK, OtherWorkNotSettledError, ProposeStage
from tests.orchestrator.propose.conftest import (
    CLIENT,
    MEMBER,
    flag,
    items,
    reply,
    run_past_the_reply,
)


def propose_lines(flow):
    return [entry for entry in flow.of(StageLine) if entry.stage is Stage.PROPOSE]


def test_a_drafted_reply_adds_proposal_version_1_and_the_work_moves_to_decide(flow, drafting):
    drafting()
    run_past_the_reply(flow)
    assert flow.step().kind is StepKind.RAN
    [proposed] = flow.of(Proposed)
    assert (proposed.number, proposed.round, proposed.by) == (1, 1, flow.model_actor)
    assert (proposed.version.client, proposed.version.member) == (CLIENT, MEMBER)
    flow.run_to(Stage.DECIDE)
    [line] = propose_lines(flow)
    assert line.outcome is Outcome.DONE
    assert line.names == ()


def test_where_it_stands_holds_the_proposal_version_of_this_round_at_propose(flow, drafting):
    drafting()
    run_past_the_reply(flow)
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.proposed is None
    flow.step()
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.proposed == flow.of(Proposed)[0]


def test_where_it_stands_leaves_out_a_proposal_version_once_the_work_has_moved_on(flow, drafting):
    drafting()
    flow.run_to(Stage.DECIDE)
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.proposed is None


@pytest.mark.parametrize("case", CaseForTheWarden)
def test_a_flag_brings_the_work_to_the_warden_called_by_the_model(flow, drafting, case):
    drafting(flag(case.value))
    run_past_the_reply(flow)
    step = flow.step()
    assert step.kind is StepKind.CAME_TO_THE_WARDEN
    [came] = flow.of(CameToTheWarden)
    assert (came.case, came.by) == (case, flow.model_actor)
    assert step.reason == came.said
    assert flow.step() == step
    assert flow.of(Proposed) == []
    assert propose_lines(flow) == []


def test_a_list_over_the_size_limit_brings_the_work_to_the_warden_called_by_the_size_check(
    flow, drafting
):
    drafting(reply(may_touch=items(flow.size_limit + 1)))
    run_past_the_reply(flow)
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    [came] = flow.of(CameToTheWarden)
    assert (came.case, came.by) == (CaseForTheWarden.TOO_BIG, SIZE_CHECK)
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN


def test_a_list_at_the_size_limit_is_a_proposal_version(flow, drafting):
    drafting(reply(may_touch=items(flow.size_limit)))
    run_past_the_reply(flow)
    flow.step()
    assert len(flow.of(Proposed)) == 1


def test_a_refused_draft_stops_the_work_and_its_reply_stays_in_the_record(flow, drafting):
    drafting("not a draft")
    run_past_the_reply(flow)
    step = flow.step()
    assert step.kind is StepKind.STOPPED
    assert step.reason == f"the draft is refused: {Refusal.NOT_A_DRAFT.value}"
    [stopped] = flow.of(Stopped)
    assert (stopped.stage, stopped.reason) == (Stage.PROPOSE, step.reason)
    [replied] = flow.of(Replied)
    assert replied.name == DRAFT_CALL
    assert flow.of(Proposed) == []
    assert flow.step().kind is StepKind.STOPPED


def test_a_reply_to_another_call_at_propose_is_not_read_as_a_draft(flow):
    flow.stages[Stage.PROPOSE].calls_then_done(ModelCall(name="other", ask="?"))
    flow.run_to(Stage.DECIDE)
    assert flow.of(Proposed) == []
    assert flow.of(Stopped) == []


def test_work_with_no_request_is_refused_by_name(flow):
    flow.stages[Stage.PROPOSE] = ProposeStage()
    flow.run_to(Stage.PROPOSE)
    kept = list(flow.record.kept)
    with pytest.raises(StageRaisedError) as raised:
        flow.step()
    assert type(raised.value.__cause__) is OtherWorkNotSettledError
    assert "what Propose takes in for other work" in str(raised.value.__cause__)
    assert flow.record.kept == kept
