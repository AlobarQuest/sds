"""Rule 11: the record names who acted. Only a person at the client doesn't accept their work."""

import pytest

from sds.orchestrator.entries import NotAccepted
from sds.orchestrator.stages import Stage


@pytest.mark.parametrize("by", ["warden", "instance", "module_actor", "model_actor"])
def test_rule_11_only_a_person_at_the_client_does_not_accept(flow, by):
    with pytest.raises(ValueError, match="can't be by"):
        NotAccepted(work=flow.work, stage=Stage.RELEASE, round=1, by=getattr(flow, by), at=flow.now)


def test_rule_11_a_person_at_the_client_is_named_on_it(flow):
    entry = NotAccepted(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.client, at=flow.now)
    assert entry.by == flow.client
