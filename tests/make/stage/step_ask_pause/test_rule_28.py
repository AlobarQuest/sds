"""Rule 28 for the pause between Make's asks of a step still running: every ask made is on the
record with its reply, and one the pause holds back is kept as a call with no reply, and reaches no
module."""

from datetime import timedelta

import pytest

from sds.orchestrator.conveyor import StepKind
from tests.make.stage.conftest import asked_again
from tests.make.stage.step_ask_pause.conftest import PAUSE, STEPS


@pytest.mark.parametrize("name", STEPS)
def test_rule_28_each_ask_made_is_kept_with_its_reply_and_a_held_one_reaches_no_module(
    paused, making, name
):
    flow, steps, _ = paused(name, PAUSE)
    held = asked_again(name, 2)

    def kept():
        """Of this step, the calls and the replies kept, and the asks the module was reached by."""
        calls = [call.name for call in making.calls() if call.name.startswith(name)]
        replies = [each.call_name for each in making.replies() if each.call_name.startswith(name)]
        return calls, replies, [asked for asked, _ in steps.reached]

    assert [flow.step().kind for _ in range(3)] == [StepKind.RAN, StepKind.REPLIED, StepKind.RAN]
    for _ in range(3):
        assert flow.step().kind is StepKind.WAITING
    assert kept() == ([name, held], [name], [name])
    flow.now += timedelta(seconds=PAUSE)
    assert flow.step().kind is StepKind.REPLIED
    assert kept() == ([name, held], [name, held], [name, held])
