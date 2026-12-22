"""A request already past Intake when a release that refuses change requests starts: it ends at the
stage where it stands, before any model is asked, and the client is asked nothing more."""

import json

import pytest

from sds.intake.change_requests import CHANGE_REQUESTS, WHY_REFUSED, ChangeRequests
from sds.orchestrator.calls import ModelCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, CaseForTheWarden, Outcome, Proposed, Replied, StageLine
from sds.orchestrator.kind_of_work import WHY_MAKE_ENDS_THE_WORK, WHY_PROPOSE_ENDS_THE_WORK
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import ORDER, Stage
from sds.propose.draft import FLAG
from tests.orchestrator.change_requests.conftest import never_called
from tests.orchestrator.propose.conftest import parts

WRITE = ModelCall(name="write the change", ask="Write it.")


def drafts(flow):
    flow.model.script = lambda asked: Reply(by=flow.model_actor, data=json.dumps(parts()))


def taken_until(flow, arrived):
    """Step with change requests taken until `arrived`, then refuse them, with no model to call."""
    flow.change_requests = ChangeRequests.TAKEN
    drafts(flow)
    for _ in range(50):
        if arrived():
            break
        flow.step()
    else:
        raise AssertionError("the work never got there")
    flow.change_requests = CHANGE_REQUESTS
    flow.model.script = never_called
    flow.model.placed.clear()


def ends_at(flow, stage):
    """The rest of the run ends the work at `stage`, with no alert and no station asked."""
    flow.person.placed.clear()
    flow.module.placed.clear()
    steps = []
    while not steps or steps[-1].kind is not StepKind.FINISHED:
        steps.append(flow.step())
        assert len(steps) < 20
    assert not any(step.alert for step in steps)
    assert flow.model.placed == flow.person.placed == flow.module.placed == []
    here = [line for line in flow.of(StageLine) if line.stage is stage]
    assert here[-1].outcome is Outcome.NOTHING_NEEDED
    assert here[-1].line == (
        "SDS refused this request, because SDS doesn't take change requests yet; it goes no further"
    )
    last = [line for line in flow.of(StageLine) if line.round == here[-1].round]
    later = last[last.index(here[-1]) + 1 :]
    assert [line.stage for line in later] == list(ORDER[ORDER.index(stage) + 1 :])
    assert all(line.outcome is Outcome.NOTHING_NEEDED for line in later)
    return here[-1], later


def test_a_request_that_reached_propose_with_nothing_asked(asked):
    taken_until(asked, lambda: asked.visits()[-1:] == [(Stage.PROPOSE, 1)])
    line, later = ends_at(asked, Stage.PROPOSE)
    assert WHY_PROPOSE_ENDS_THE_WORK.read(line.facts) is not None
    assert later[0].line == f"nothing was needed, because {WHY_REFUSED}"


def test_a_request_whose_draft_call_is_out_isnt_asked_again(asked):
    taken_until(asked, lambda: asked.of(Called))
    assert asked.of(Replied) == []
    ends_at(asked, Stage.PROPOSE)


def test_a_request_whose_draft_is_in_the_record_gets_no_proposal(asked):
    taken_until(asked, lambda: asked.of(Replied))
    ends_at(asked, Stage.PROPOSE)
    assert asked.of(Proposed) == []


def test_a_request_at_decide_ends_there_and_the_client_isnt_asked(asked):
    taken_until(asked, lambda: asked.visits()[-1:] == [(Stage.DECIDE, 1)])
    ends_at(asked, Stage.DECIDE)


def test_a_request_the_client_approved_ends_at_make_before_a_model_writes_it(asked):
    asked.stages[Stage.MAKE].calls_then_done(WRITE)
    taken_until(asked, lambda: asked.visits()[-1:] == [(Stage.MAKE, 1)])
    line, _ = ends_at(asked, Stage.MAKE)
    assert WHY_MAKE_ENDS_THE_WORK.read(line.facts) is not None


def test_a_request_whose_call_at_make_is_out_isnt_asked_again(asked):
    asked.stages[Stage.MAKE].calls_then_done(WRITE)
    taken_until(asked, lambda: any(called.call == WRITE for called in asked.of(Called)))
    ends_at(asked, Stage.MAKE)


def test_a_request_whose_round_failed_ends_at_make_in_the_next_round(asked):
    asked.stages[Stage.MAKE].calls_then_done(WRITE)
    asked.stages[Stage.VERIFY].script = lambda given: Returned(Outcome.FAILED, "a check failed")
    taken_until(asked, lambda: asked.visits()[-1:] == [(Stage.VERIFY, 1)])
    line, _ = ends_at(asked, Stage.MAKE)
    assert line.round == 2


def test_a_request_that_came_to_the_warden_waits_for_the_warden_with_no_model_called(asked):
    asked.change_requests = ChangeRequests.TAKEN
    vague = json.dumps({FLAG: CaseForTheWarden.TOO_VAGUE.value})
    asked.model.script = lambda placed: Reply(by=asked.model_actor, data=vague)
    assert asked.run().kind is StepKind.CAME_TO_THE_WARDEN
    asked.change_requests = CHANGE_REQUESTS
    asked.model.script = never_called
    assert asked.step().kind is StepKind.CAME_TO_THE_WARDEN


@pytest.mark.parametrize("stage", [Stage.PROPOSE, Stage.MAKE])
def test_the_refusal_lifted_the_model_is_asked_as_before(asked, stage):
    asked.stages[Stage.MAKE].calls_then_done(WRITE)
    asked.change_requests = ChangeRequests.TAKEN
    drafts(asked)
    asked.run()
    assert stage in [placed.stage for placed in asked.model.placed]
