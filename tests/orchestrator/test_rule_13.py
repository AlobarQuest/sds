"""Rule 13, the conveyor's part: a model never holds a secret. A call to a model that holds a
secret's shape stops the work before the model is asked, so the model is never given it.

Each secret's shape comes from `sds.record.secret_samples`, joined from pieces when the tests run.
"""

import pytest

from sds.orchestrator.calls import ModelCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES


@pytest.mark.parametrize("value", [value for _, value in SECRET_SAMPLES])
def test_rule_13_a_model_call_that_holds_a_secret_never_reaches_the_model(flow, value):
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask=f"use {value}"))

    steps = [flow.step().kind for _ in range(12)]

    assert steps[-1] is StepKind.STOPPED
    assert flow.model.placed == []
    assert flow.of(Called) == []
