"""Rule 35, the runner's part: the Warden's stop is read on every pass and stops all acting. No
reporter runs and no work moves while it's on; the alarm, which only reports, still runs."""

import pytest

from sds.instance.run import Runner
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_halts_every_act_of_a_pass(wired, record, clock, stop, registry, switch):
    runner = Runner(wired, clock)
    runner.one_pass()
    kept = list(record.kept)
    stop.switch = switch
    asked = len(registry.sent)
    clock.later(60)
    runner.one_pass()
    assert record.kept == kept
    assert len(registry.sent) == asked


def test_rule_35_a_stop_on_from_the_start_lets_no_work_in(wired, record, clock, stop, registry):
    stop.switch = Switch.STOPPED
    Runner(wired, clock).one_pass()
    assert record.kept == []
    assert registry.sent == []


def test_rule_35_the_stop_lifted_lets_the_next_pass_act(wired, record, clock, stop):
    stop.switch = Switch.STOPPED
    runner = Runner(wired, clock)
    runner.one_pass()
    stop.switch = Switch.CLEAR
    runner.one_pass()
    assert record.kept != []
