"""Rule 30 at Propose: the model's draft is checked before it's used. A refused draft stops the
work for a reason in fixed words, and the reply it came from stays in the record."""

import json

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import CameToTheWarden, Proposed, Replied, Stopped
from sds.propose.draft import Refusal
from tests.orchestrator.propose.conftest import WORDS, flag, parts, reply

REFUSED = {
    Refusal.NOT_A_DRAFT: WORDS,
    Refusal.PART_NOT_ITS_OWN: json.dumps(parts(**{WORDS: WORDS})),
    Refusal.WRONG_SHAPE: reply(restatement=[WORDS]),
    Refusal.UNKNOWN_CASE: flag(WORDS),
}


@pytest.mark.parametrize("refusal", REFUSED)
def test_rule_30_a_refused_draft_stops_the_work_with_no_word_of_the_reply(flow, drafting, refusal):
    drafting(REFUSED[refusal])
    step = flow.run()
    assert step.kind is StepKind.STOPPED
    assert step.reason == f"the draft is refused: {refusal.value}"
    assert WORDS not in step.reason
    [stopped] = flow.of(Stopped)
    assert stopped.reason == step.reason
    [replied] = flow.of(Replied)
    assert WORDS in replied.reply.data
    assert flow.of(Proposed) == []
    assert flow.of(CameToTheWarden) == []
