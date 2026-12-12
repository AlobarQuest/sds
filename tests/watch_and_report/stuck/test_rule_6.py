"""Rule 6: every stage is accounted for. A refused rollback, for each of its reasons, a head read
after the revert that isn't the revert commit, and a refused deploy of the revert each give the
work out as stuck at Watch and report, naming the reply in this round that holds why, and the stage
contract passes it (D-154 addition 2, D-158, D-162)."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import contract_problems
from tests.watch_and_report.stuck.conftest import STUCK


@pytest.mark.parametrize(("due", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_6_each_refusal_after_the_failed_health_check_gives_the_work_out_as_stuck(due, name):
    at = due()

    returned = at.run()

    assert returned.outcome is Outcome.STUCK
    assert returned.stuck_on == name
    assert (returned.call, returned.names, returned.facts, returned.held) == (None, (), (), None)
    assert contract_problems(at.given(), returned) == ()
