"""Rule 30 and rule 23 on the conveyor: what arrived from outside SDS stays in the reply it arrived
in. The stuck entry after the failed health check, and what the step says, carry none of GitHub's
or the landlord's words."""

import pytest

from sds.orchestrator.entries import Stuck
from tests.orchestrator.watch_and_report.stuck.conftest import OUTSIDE, stuck_on_the


@pytest.mark.parametrize("way", ["revert", "head", "deploy"])
def test_rule_30_the_stuck_entry_says_nothing_from_outside(way):
    watching, _ = stuck_on_the(way)

    [stuck] = watching.flow.of(Stuck)

    assert not [words for words in OUTSIDE if words in stuck.said]
