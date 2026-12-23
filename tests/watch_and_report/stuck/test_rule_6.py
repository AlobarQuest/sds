"""Rule 6: every stage is accounted for. Each way the rollback after a failed health check can't go
on gives the work out as stuck at Watch and report, naming the reply in this round that holds why,
and the stage contract passes it (D-154 addition 2, D-158, D-162)."""

import pytest

from sds.orchestrator.stage_contract import contract_problems
from tests.watch_and_report.conftest import stuck
from tests.watch_and_report.stuck.conftest import STUCK


@pytest.mark.parametrize(("due", "line", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_6_each_step_that_cant_go_on_gives_the_work_out_as_stuck(due, line, name):
    at = due()

    returned = at.run()

    stuck(returned, line, name)
    assert (returned.names, returned.facts) == ((), ())
    assert contract_problems(at.given(), returned) == ()
