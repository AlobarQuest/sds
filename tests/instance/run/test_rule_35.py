"""Rule 35, the runner's part: the Warden's stop is read on every pass and stops all acting. No
reporter runs and no work moves while it's on; the alarm, which only reports, still runs. A pass
never waits on a backup's ask: a stop set while one is in flight holds every lane by the next pass,
and the ask's reply is still kept."""

import threading
from dataclasses import replace

import pytest
from structlog.testing import capture_logs

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.alarm import Alarm
from sds.instance.alert_keys import WorkAlerts
from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.instance.wardens_stop import StopFile
from sds.instance.wiring import wire
from sds.orchestrator.entries import Replied
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop
from tests.instance.conftest import HELD_EVERY
from tests.instance.run.conftest import CREDENTIAL, changed, named
from tests.members_and_directives.backup.conftest import BackupFlow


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
def test_rule_35_any_other_text_cant_be_read_and_stops_all_acting(tmp_path, text):
    path = tmp_path / "stop"
    path.write_bytes(text)
    assert read_stop(StopFile(path), Stage.MAKE).switch is Switch.UNREADABLE


@pytest.mark.parametrize("text", [b"stop", b"stop\n"])
def test_rule_35_the_text_stop_is_the_wardens_stop(tmp_path, text):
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

    def stopping_after_the_first_read(method, url, headers, body, timeout, largest_body=None):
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


def test_rule_35_a_stop_during_a_backups_ask_holds_every_lane_by_the_next_pass_and_keeps_its_reply(
    wired, clock, stop, registry
):
    flow = BackupFlow()
    flow.stop = stop
    flow.lane = flow.a_lane()
    gate, answered, threads = threading.Event(), threading.Event(), []
    back_up = flow.backups.back_up

    def gated(resource, ask_id):
        gate.wait(5)
        answer = back_up(resource, ask_id)
        answered.set()
        return answer

    def on_a_thread(run):
        threads.append(threading.Thread(target=run, daemon=True))
        threads[-1].start()

    flow.backups.back_up = gated
    flow.modules = {
        SECRET_STORE: StationOffTheLoop(flow.modules[SECRET_STORE], Background(start=on_a_thread))
    }
    orchestrator = flow.orchestrator
    runner = Runner(
        replace(
            wired,
            orchestrator=orchestrator,
            alarm=Alarm(orchestrator, wired.sender, WorkAlerts("instance-1"), HELD_EVERY),
            reporters=(*wired.reporters, *named(flow.lane)),
            works=flow.record,
            stop=stop,
        ),
        clock,
    )

    runner.one_pass()
    assert not answered.is_set()
    assert len(threads) == 1
    stop.switch = Switch.STOPPED
    gate.set()
    threads[0].join(5)
    asked = len(registry.sent)
    clock.later(60)
    runner.one_pass()

    replies = [entry for entry in flow.of(Replied) if entry.stage is Stage.RELEASE]
    assert [entry.at for entry in replies] == [clock.now]
    assert len(flow.backups.asked) == 1
    assert len(threads) == 1
    assert len(registry.sent) == asked


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_a_stop_set_in_the_middle_of_a_pass_starts_no_lane_after_it(
    wired, clock, stop, hub, switch
):
    ran = []

    class Lane:
        def __init__(self, name, sets=None):
            self.name, self.sets = name, sets

        def report(self, now):
            ran.append(self.name)
            stop.switch = self.sets or stop.switch
            return ()

    first, *others = named(Lane("first", sets=switch), Lane("acts"), Lane("only alerts"))
    others[-1] = replace(others[-1], only_alerts=True)

    Runner(replace(wired, reporters=(first, *others)), clock).one_pass()

    assert ran == ["first", "only alerts"]
    raised = [alert["title"] for alert in hub.sent if alert["status"] == "firing"]
    unreadable = RunnerAlert.STOP_UNREADABLE.title
    assert raised == ([unreadable] if switch is Switch.UNREADABLE else [])
