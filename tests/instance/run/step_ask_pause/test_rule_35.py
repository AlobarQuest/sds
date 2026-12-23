"""Rule 35 for the pause between Make's asks of an install still running: the Warden's stop is read
while an ask waits, and no ask is made under it, however long ago its pause ended."""

from datetime import timedelta

from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.make.stage.conftest import INSTALL, asked_again
from tests.make.stage.step_ask_pause.conftest import PAUSE


def test_rule_35_a_stop_set_during_a_pause_holds_the_ask_until_its_lifted(installing):
    flow, steps, runner = installing(2)
    runner.one_pass()
    asked_of = []

    def stopped(stage):
        asked_of.append(stage)
        return Switch.STOPPED

    flow.stop.script = stopped
    kept = list(flow.record.kept)
    for _ in range(3):
        flow.now += timedelta(seconds=PAUSE)
        asked_of.clear()
        runner.one_pass()
        assert Stage.MAKE in asked_of
    assert [asked for asked, _ in steps.reached] == [INSTALL]
    assert flow.record.kept == kept

    flow.stop.script = lambda stage: Switch.CLEAR
    runner.one_pass()
    assert [asked for asked, _ in steps.reached] == [INSTALL, asked_again(INSTALL, 2)]
