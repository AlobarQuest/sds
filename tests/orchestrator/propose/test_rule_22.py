"""Rule 22 at Propose: nothing a model returns decides. Propose's stage never reads the model's
draft; only the conveyor's draft read does, and it accepts a shape or refuses it."""

from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, Replied
from sds.orchestrator.stages import Stage
from sds.propose.stage import ProposeStage
from tests.orchestrator.conftest import Flow, ScriptedStage
from tests.orchestrator.propose.conftest import reply, requested


class Watched(ScriptedStage):
    """Propose's stage, with what it was given and gave back kept for the test."""

    def __init__(self):
        super().__init__(Stage.PROPOSE)
        self.returned = []

    def run(self, given):
        self.given.append(given)
        returned = ProposeStage().run(given)
        self.returned.append(returned)
        return returned


def run_with(draft):
    flow = Flow()
    watched = Watched()
    flow.stages[Stage.PROPOSE] = watched
    flow.record.add(requested(flow))
    flow.model.script = lambda placed: Reply(by=flow.model_actor, data=draft)
    flow.run_to(Stage.DECIDE)
    return flow, watched


def test_rule_22_two_drafts_that_differ_only_in_their_text_give_back_the_same():
    first, watched_first = run_with(reply(restatement="Add a page of invoices."))
    second, watched_second = run_with(reply(restatement="Add a page of receipts."))
    assert first.of(Proposed) != second.of(Proposed)
    assert len(watched_first.returned) == 2
    assert watched_first.returned == watched_second.returned


def test_rule_22_the_stage_is_given_no_word_of_the_models_reply():
    flow, watched = run_with(reply())
    [stored] = flow.of(Replied)
    assert stored.reply.data
    seen = [
        entry for given in watched.given for entry in given.entries if isinstance(entry, Replied)
    ]
    assert seen
    assert {entry.reply.data for entry in seen} == {""}


def test_rule_22_the_conveyor_reads_the_draft_only_once_the_reply_is_stored(flow, drafting):
    drafting()
    flow.run_to(Stage.PROPOSE)
    flow.step()
    assert flow.step().kind is StepKind.REPLIED
    assert flow.of(Proposed) == []
    assert flow.step().kind is StepKind.RAN
    assert len(flow.of(Proposed)) == 1
