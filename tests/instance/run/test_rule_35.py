"""Rule 35, the runner's part: the Warden's stop is read on every pass and stops all acting. No
reporter runs and no work moves while it's on; the alarm, which only reports, still runs."""

import pytest
from structlog.testing import capture_logs

from sds.instance.runner import Runner
from sds.instance.wardens_stop import StopFile
from sds.instance.wiring import wire
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop
from tests.instance.run.conftest import CREDENTIAL, changed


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


@pytest.mark.parametrize("text", [b"clear", b"clear\n"])
def test_rule_35_only_the_text_clear_lets_the_instance_act(tmp_path, text):
    path = tmp_path / "stop"
    path.write_bytes(text)
    assert StopFile(path).ask(Stage.MAKE) is Switch.CLEAR


@pytest.mark.parametrize("text", [b"", b"Clear", b"clear\n\n", b" clear", b"stopped", b"\xff"])
def test_rule_35_any_other_text_stops_all_acting(tmp_path, text):
    path = tmp_path / "stop"
    path.write_bytes(text)
    assert read_stop(StopFile(path), Stage.MAKE).switch is Switch.STOPPED


def test_rule_35_a_missing_stop_file_stops_all_acting_and_the_pass_logs_why(
    tmp_path, settings, outside, record, clock
):
    stop = StopFile(tmp_path / "missing")
    with capture_logs() as logs:
        Runner(
            wire(settings, changed(outside, stop=stop), clock=clock, credential=CREDENTIAL), clock
        ).one_pass()
    assert record.kept == []
    [held] = [log for log in logs if log["event"] == "the Warden's stop holds the reporters"]
    assert held["reason"] == "the Warden's stop can't be read: FileNotFoundError"


def test_rule_35_a_stop_turned_on_during_a_report_admits_no_further_fact(
    settings, outside, record, clock, stop, dependencies, registry
):
    dependencies.locked = {"is-odd": "1.3.0", "left-pad": "1.3.0"}

    def stopping_after_the_first_read(method, url, headers, body, timeout):
        stop.switch = Switch.STOPPED
        return registry(method, url, headers, body, timeout)

    from sds.identity_and_secrets.outbound import Outbound
    from sds.modules.npm_registry.reader import HOST

    outbound = Outbound(stopping_after_the_first_read, sleep=lambda seconds: None)
    Runner(
        wire(settings, changed(outside, outbound=outbound), clock=clock, credential=CREDENTIAL),
        clock,
    ).one_pass()
    assert record.kept == []
    assert [sent.url for sent in registry.sent] == [f"https://{HOST}/is-odd/latest"]
