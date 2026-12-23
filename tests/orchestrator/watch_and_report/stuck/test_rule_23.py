"""Rule 23 on the conveyor: what a reply said goes no further than the reply. The Warden's close of
work stuck after its failed health check, its account, and Watch and report's line after it hold
none of GitHub's words, which stand in here for a secret a reply could hold."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.entries import Closed
from tests.orchestrator.watch_and_report.stuck.conftest import MARKER, close, lift, stuck_on_the


@pytest.mark.parametrize("way", ["revert", "put"])
def test_rule_23_the_close_of_a_refused_rollback_holds_none_of_githubs_words(way):
    watching, _ = stuck_on_the(way)

    answer = close(watching)
    lift(watching)
    watching.run()

    assert answer == STORED
    [closed] = watching.flow.of(Closed)
    [line] = watching.lines()
    assert MARKER not in repr(closed)
    assert MARKER not in line.line
