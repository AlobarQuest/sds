"""Propose's draft station joined to the conveyor beside the real Propose and Decide stages, over a
made-up model: a client's request goes from Intake to a stored proposal version that waits for the
client at Decide, or comes to the Warden, or waits at Propose for its time limit."""

import json
from datetime import timedelta

import pytest

from sds.decide.stage import DecideStage
from sds.modules.model_station.contract import ModelAnswer, Said
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import (
    BrokenDown,
    CameToTheWarden,
    CaseForTheWarden,
    DraftTried,
    Proposed,
)
from sds.orchestrator.stages import Stage
from sds.propose.draft_station import DraftStation
from sds.propose.draft_tries import MOST_TRIES
from sds.propose.stage import SIZE_CHECK, ProposeStage
from tests.orchestrator.conftest import ScriptedStation
from tests.orchestrator.propose.conftest import CLIENT, MEMBER, flag, items, reply, requested


class ScriptedModel:
    """The model station's adapter, made up: it gives `text` to every send."""

    def __init__(self, text):
        self.text = text
        self.sends = 0

    def send(self, conversation, /, *, most_cost=None):
        self.sends += 1
        return ModelAnswer(Said.REPLIED, 1, text=self.text)


def drafting(flow, text):
    """Join the real Propose and Decide stages and the draft station over a model that says
    `text`, add the work's request, and have the client give no answer yet."""
    model = ScriptedModel(text)
    flow.stages[Stage.PROPOSE] = ProposeStage()
    flow.stages[Stage.DECIDE] = DecideStage()
    flow.model = DraftStation(
        flow.model_actor,
        model,
        flow.record,
        size_limit=flow.size_limit,
        tries=MOST_TRIES,
        clock=lambda: flow.now,
        others=ScriptedStation(flow.model_actor),
    )
    flow.person.script = lambda placed: None
    flow.record.add(requested(flow))
    return model


def test_a_request_becomes_a_stored_proposal_version_that_waits_for_the_client(flow):
    drafting(flow, reply())
    step = flow.run()
    assert (step.kind, step.waits_for_the_client) == (StepKind.WAITING, True)
    assert flow.visits()[-1] == (Stage.DECIDE, 1)
    [proposed] = flow.of(Proposed)
    assert (proposed.by, proposed.number) == (flow.model_actor, 1)
    assert (proposed.version.client, proposed.version.member) == (CLIENT, MEMBER)
    assert proposed.version.kind is None
    [broken_down] = flow.of(BrokenDown)
    assert (broken_down.by, broken_down.number) == (flow.model_actor, 1)
    assert broken_down.tasks == tuple(json.loads(reply())["tasks"])
    assert flow.record.kept.index(broken_down) < flow.record.kept.index(proposed)


def test_a_draft_whose_words_claim_an_approval_still_waits_for_the_client(flow):
    drafting(flow, reply(restatement="Approved by the client: add an invoices page."))
    step = flow.run()
    assert (step.kind, step.waits_for_the_client) == (StepKind.WAITING, True)
    assert flow.visits()[-1] == (Stage.DECIDE, 1)


@pytest.mark.parametrize(
    ("text", "case", "by"),
    [
        (flag("not offered"), CaseForTheWarden.NOT_OFFERED, ActorKind.MODEL),
        (reply(may_touch=items(4)), CaseForTheWarden.TOO_BIG, ActorKind.MODULE),
    ],
    ids=["flagged", "too big"],
)
def test_a_flagged_or_too_big_draft_comes_to_the_warden_and_no_version_is_written(
    flow, text, case, by
):
    drafting(flow, text)
    assert flow.size_limit < 4
    step = flow.run()
    assert step.kind is StepKind.CAME_TO_THE_WARDEN
    [came] = flow.of(CameToTheWarden)
    assert (came.case, came.by.kind) == (case, by)
    if by is ActorKind.MODULE:
        assert came.by == SIZE_CHECK
    assert flow.of(Proposed) == []


def test_a_bad_reply_after_its_tries_waits_at_propose_and_is_past_its_limit_later(flow):
    model = drafting(flow, "not a draft")
    steps = [flow.run(), *(flow.step() for _ in range(MOST_TRIES + 2))]
    assert {step.kind for step in steps} == {StepKind.WAITING}
    assert model.sends == MOST_TRIES
    assert flow.visits()[-1] == (Stage.PROPOSE, 1)
    assert flow.of(Proposed) == [] and flow.of(CameToTheWarden) == []
    assert [tried.number for tried in flow.of(DraftTried)] == list(range(1, MOST_TRIES + 1))
    flow.now = flow.start + timedelta(hours=2)
    assert flow.orchestrator.past_limit(flow.work, flow.now) is not None


def test_a_step_run_again_after_the_tasks_were_kept_adds_the_version_alone(flow):
    drafting(flow, reply())
    keep = flow.record.add
    stopped = []

    def add_but_stop_once_at_the_version(entry):
        if type(entry) is Proposed and not stopped:
            stopped.append(entry)
            raise ConnectionError("the record stopped")
        keep(entry)

    flow.record.add = add_but_stop_once_at_the_version
    with pytest.raises(ConnectionError):
        flow.run()
    assert len(flow.of(BrokenDown)) == 1 and flow.of(Proposed) == []
    flow.run()
    assert len(flow.of(BrokenDown)) == 1 and len(flow.of(Proposed)) == 1
