"""Rule 23 at Propose: a draft that holds a secret's shape is stopped by the record's screen, as
any reply is, and nothing is read from it."""

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, Replied, Stopped
from sds.propose.stage import DRAFT_CALL
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.propose.conftest import reply


@pytest.mark.parametrize("shape", range(len(SECRET_SAMPLES)))
def test_rule_23_a_draft_that_holds_a_secret_is_stopped_before_it_is_kept(flow, drafting, shape):
    kind, value = SECRET_SAMPLES[shape]
    drafting(reply(restatement=f"Use {value}."))
    step = flow.run()
    assert step.kind is StepKind.STOPPED
    assert kinds_in(step.reason) == []
    assert step.reason == f"the reply to {DRAFT_CALL} holds a secret's shape: {kind}"
    assert flow.of(Replied) == []
    assert flow.of(Proposed) == []
    assert len(flow.of(Stopped)) == 1
