"""Rule 22 at Propose: nothing a model returns decides. Propose's stage never reads the model's
draft; only the conveyor's draft read does, and it accepts a shape or refuses it. A model never says
the work's kind of change, so no proposal version by a model, or by the Warden standing in for one,
holds a kind."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, Replied
from sds.orchestrator.stages import Stage
from sds.propose.stage import ProposeStage
from sds.record.samples import MODEL, NOON, VERSION, WARDEN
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


# Put in every text of a refused version, and looked for in the refusal.
WORDS = "words-of-a-refused-version"
WORDY = replace(
    VERSION,
    restatement=WORDS,
    what_would_change=WORDS,
    what_the_client_sees=WORDS,
    kind=f"{WORDS}-kind",
)


def _proposed(by, version):
    return Proposed(
        work="w", stage=Stage.PROPOSE, round=1, by=by, at=NOON, number=1, version=version
    )


@pytest.mark.parametrize("by", [MODEL, WARDEN])
def test_rule_22_a_version_by_a_model_or_the_warden_that_holds_a_kind_is_refused(by):
    with pytest.raises(ValueError, match="holds no kind of change") as refused:
        _proposed(by, WORDY)
    assert WORDS not in str(refused.value)


@pytest.mark.parametrize("by", [MODEL, WARDEN])
def test_rule_22_a_version_by_a_model_or_the_warden_with_no_kind_is_kept(by):
    entry = _proposed(by, VERSION)
    assert (entry.by, entry.version.kind) == (by, None)
