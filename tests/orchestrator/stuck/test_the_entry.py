"""The stuck entry is at Release, and names a call."""

import pytest

from sds.orchestrator.stages import Stage
from tests.orchestrator.stuck.conftest import stuck_entry


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.RELEASE])
def test_it_is_refused_at_any_stage_but_release(flow, stage):
    with pytest.raises(ValueError, match="^work is stuck only at Release$"):
        stuck_entry(flow, stage=stage)


@pytest.mark.parametrize("call_name", ["", "  ", None, 1])
def test_it_is_refused_without_a_call_name(flow, call_name):
    with pytest.raises(ValueError, match="^a stuck entry names the call whose reply refused$"):
        stuck_entry(flow, call_name)


def test_it_says_the_stage_and_the_call_and_not_the_reply(flow):
    assert stuck_entry(flow).said == (
        "GitHub refused the merge at Release, and its reason is in the record, "
        "in the reply to the call merge"
    )
