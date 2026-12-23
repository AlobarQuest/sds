"""Rule 30: what the health module replies is checked before it's used. A reply that isn't one of
the three answers is couldn't check: never an app that's down, and never a restart."""

from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("answer", ["failed", False, None])
def test_rule_30_a_reply_that_isnt_an_answer_is_never_down(flow, answer):
    flow.lane = flow.a_lane(health=lambda host, path: SimpleNamespace(answer=answer))

    assert flow.report() == ()
    assert flow.downs == []
    assert flow.works() == ()
