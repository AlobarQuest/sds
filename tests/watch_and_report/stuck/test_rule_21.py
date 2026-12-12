"""Rule 21: a retry is always safe. Work stuck after the failed health check gives out the same
stuck on every step run again with no retry of the Warden's, and asks nothing new."""

import pytest

from sds.orchestrator.entries import Outcome
from tests.watch_and_report.stuck.conftest import STUCK


@pytest.mark.parametrize(("due", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_21_stuck_work_run_again_gives_the_same_stuck_and_asks_nothing(due, name):
    at = due()

    first, again = at.run(), at.run()

    assert first == again
    assert first.outcome is Outcome.STUCK
    assert first.stuck_on == name
