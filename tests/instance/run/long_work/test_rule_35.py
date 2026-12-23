"""Rule 35, for a long attempt: the Warden's stop, set in the middle, prevents the next send, write,
and command, and ends the attempt with its own outcome. A stop that can't be read is a stop."""

import pytest

from sds.identity_and_secrets.landlord_launch_run import Run, RunAnswer
from sds.instance.off_the_loop import Background, ReporterOffTheLoop
from sds.instance.runner import Runner
from sds.make.attempt import Ended
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.instance.run.conftest import changed, named, unwrapped
from tests.make.change.conftest import DONE, TEST, WRITE, Model


def stopped(stage):
    return Switch.STOPPED


def unreadable(stage):
    raise OSError("made-up")


@pytest.mark.parametrize("stop", [stopped, unreadable])
@pytest.mark.parametrize("reply", [WRITE, TEST])
def test_rule_35_a_stop_during_a_send_prevents_the_next_write_or_command(long_flow, stop, reply):
    model = Model(reply, DONE)
    flow = long_flow(model)
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()

    flow.stop.script = stop
    flow.finish_the_attempt()
    flow.runner.one_pass()

    assert (flow.landlord.writes, flow.landlord.runs) == ([], [])
    assert len(model.sent) == 1
    assert flow.attempts_ended() == [Ended.STOPPED]


@pytest.mark.parametrize("stop", [stopped, unreadable])
@pytest.mark.parametrize(("acts", "reply"), [("write_files", WRITE), ("run_in_launch", TEST)])
def test_rule_35_a_stop_during_a_write_or_a_command_prevents_the_next_send(
    long_flow, stop, acts, reply
):
    model = Model(reply, DONE)
    flow = long_flow(model)
    setattr(flow.landlord, acts, flow.gate.holds(getattr(flow.landlord, acts)))
    flow.start_an_attempt()

    flow.stop.script = stop
    flow.finish_the_attempt()
    flow.runner.one_pass()

    assert len(model.sent) == 1
    assert flow.attempts_ended() == [Ended.STOPPED]


def test_rule_35_a_stop_while_a_command_still_runs_ends_the_attempt(long_flow):
    flow = long_flow(Model(TEST, DONE))
    asked = []

    def still_running(**named):
        asked.append(named["step"])
        return RunAnswer(Run.RUNNING)

    flow.landlord.run_in_launch = flow.gate.holds(still_running)
    flow.start_an_attempt()

    flow.stop.script = stopped
    flow.finish_the_attempt()
    flow.runner.one_pass()

    assert asked == [1]
    assert flow.attempts_ended() == [Ended.STOPPED]


def test_rule_35_nothing_moves_under_the_stop_and_the_same_round_goes_on_once_its_lifted(
    long_flow,
):
    model = Model(WRITE, WRITE, DONE)
    flow = long_flow(model)
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()
    flow.stop.script = stopped
    flow.finish_the_attempt()
    flow.runner.one_pass()
    kept = list(flow.record.kept)
    flow.runner.one_pass()
    assert flow.record.kept == kept

    flow.stop.script = lambda stage: Switch.CLEAR
    flow.passes_until_it_leaves_make()

    assert flow.attempts_ended() == [Ended.STOPPED, Ended.DONE]
    assert (flow.place().stage, flow.place().round) == (Stage.VERIFY, 1)


def test_rule_35_reports_of_a_run_done_before_the_stop_are_raised_under_it(
    wired, clock, stop, hub, dependencies
):
    waiting = []
    dependencies.raises = OSError("made-up")
    npm = unwrapped(wired.reporters[0])
    off = ReporterOffTheLoop(npm, Background(start=waiting.append, grace=0))
    runner = Runner(changed(wired, reporters=named(off)), clock)
    runner.one_pass()
    assert hub.sent == []

    waiting.pop()()
    stop.switch = Switch.STOPPED
    runner.one_pass()

    assert [alert["title"] for alert in hub.sent] == ["A report couldn't check"]
    assert waiting == []
