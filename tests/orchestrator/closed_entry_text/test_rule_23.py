"""Rule 23: a secret never appears in the record. What a close or a cancel says is screened as every
other text the record keeps, so a text that holds a secret's shape is refused, and the refusal
doesn't repeat it. Each shape comes from `sds.record.secret_samples`, joined when the tests run."""

import pytest

from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.stages import Stage
from sds.record.errors import SecretInEntryError
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.conftest import START, Flow

KINDS = {Closed: Flow.warden, Cancelled: Flow.client}


@pytest.mark.parametrize("kind", KINDS, ids=[kind.__name__ for kind in KINDS])
@pytest.mark.parametrize(("shape", "value"), SECRET_SAMPLES, ids=[s for s, _ in SECRET_SAMPLES])
def test_rule_23_a_text_that_holds_a_secrets_shape_is_refused_and_never_repeated(
    kind, shape, value
):
    flow = Flow()
    entry = kind(
        work=flow.work,
        stage=Stage.MAKE,
        round=1,
        by=KINDS[kind],
        at=START,
        account=f"Make had made {value}",
    )
    with pytest.raises(SecretInEntryError) as refused:
        flow.record.add(entry)
    assert shape in refused.value.kinds
    assert value not in str(refused.value)
    assert flow.record.kept == []
