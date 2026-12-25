"""What the Warden's forms say of work that ended: what the act does there, which isn't what it does
to work under way."""

import pytest

from sds.orchestrator.entries import Stopped
from sds.orchestrator.stages import Stage
from tests.change_manager.acts.test_from_the_page_to_the_record import (
    ended_at_the_last_stage,
    ended_then_late,
    ended_then_stopped,
    late,
    stuck,
)

TRIES_AGAIN = "SDS tries the step again where the work stands."
GOES_ON = (
    "Retry it: SDS lifts the stop, and the work, already closed or cancelled, goes on to Watch and"
    " report. The step where it stopped doesn't run again."
)
CLOSES = "Close it: the work ends, and no release of it starts after that."
CLOSES_AGAIN = (
    "Close it for good: the work, already closed or cancelled, ends where it stands, and SDS does"
    " no more for it, such as deleting its branches or finishing a rollback. The record then names"
    " each branch SDS left or may have left. A hold on its change stays until you lift it."
)


def last_stage_stopped():
    flow = ended_at_the_last_stage("closed")
    place = {"work": flow.work, "stage": Stage.WATCH_AND_REPORT, "round": 1, "at": flow.now}
    flow.record.add(Stopped(**place, by=flow.instance, reason="made up"))
    return flow


@pytest.mark.parametrize(
    ("make", "says", "never"),
    [
        (stuck, [TRIES_AGAIN, CLOSES], [GOES_ON, CLOSES_AGAIN]),
        (lambda: late(Stage.VERIFY), [CLOSES], [CLOSES_AGAIN]),
        (
            lambda: ended_then_stopped(Stage.MAKE, "closed"),
            [GOES_ON, CLOSES_AGAIN],
            [TRIES_AGAIN, CLOSES],
        ),
        (
            lambda: ended_then_stopped(Stage.VERIFY, "cancelled"),
            [GOES_ON, CLOSES_AGAIN],
            [TRIES_AGAIN, CLOSES],
        ),
        (last_stage_stopped, [TRIES_AGAIN, CLOSES_AGAIN], [GOES_ON, CLOSES]),
        (lambda: ended_then_late("closed"), [CLOSES_AGAIN], [CLOSES]),
    ],
    ids=[
        "stuck",
        "late",
        "closed, then stopped",
        "cancelled, then stopped",
        "closed, then stopped at Watch and report",
        "closed, then late",
    ],
)
def test_a_form_says_what_its_act_does_to_the_work_as_it_stands(make, says, never, people):
    _client, warden = people(make())
    text = warden.page().text
    for words in says:
        assert words in text
    for words in never:
        assert words not in text
