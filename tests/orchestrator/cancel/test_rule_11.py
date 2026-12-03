"""Rule 11, a cancel's part: a cancel names the person at the client who made it (D-109)."""

import pytest

from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage


@pytest.mark.parametrize("by", ["warden", "instance", "module_actor", "model_actor"])
def test_rule_11_only_a_person_at_the_client_cancels(flow, by):
    with pytest.raises(ValueError, match="can't be by"):
        Cancelled(work=flow.work, stage=Stage.MAKE, round=1, by=getattr(flow, by), at=flow.start)


def test_rule_11_a_cancel_names_who_made_it(flow):
    entry = Cancelled(work=flow.work, stage=Stage.MAKE, round=1, by=flow.client, at=flow.start)
    assert entry.by == flow.client
