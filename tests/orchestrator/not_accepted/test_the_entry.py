"""The client's not accepting the result of a round of work they asked for (D-132): at Release,
with a reason that is text, or none. Its key has no name, so a round holds one."""

import pytest

from sds.orchestrator.entries import Accepted, NotAccepted
from sds.orchestrator.stages import Stage


def entry(flow, **changed):
    values = {"work": flow.work, "stage": Stage.RELEASE, "round": 1, "by": flow.client}
    return NotAccepted(**(values | changed), at=flow.now)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.RELEASE])
def test_it_is_refused_at_any_stage_but_release(flow, stage):
    with pytest.raises(ValueError, match="its stage is Release"):
        entry(flow, stage=stage)


@pytest.mark.parametrize("reason", ["", "  \n", 7, b"bytes", ("a",)])
def test_a_blank_or_not_text_reason_is_refused(flow, reason):
    with pytest.raises(ValueError, match="a reason for not accepting is text, or there's none"):
        entry(flow, reason=reason)


def test_it_may_have_no_reason(flow):
    assert entry(flow).reason is None


def test_it_keeps_the_reason_as_given(flow):
    assert entry(flow, reason="  not this\n").reason == "  not this\n"


def test_its_key_has_no_name_so_a_round_holds_one(flow):
    assert entry(flow).name == ""
    assert entry(flow, reason="one").key == entry(flow, reason="another").key
    assert entry(flow, round=2).key != entry(flow).key


def test_it_is_a_kind_of_its_own(flow):
    accepted = Accepted(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.client, at=flow.now)
    assert entry(flow).key != accepted.key
    assert not isinstance(entry(flow), Accepted)
