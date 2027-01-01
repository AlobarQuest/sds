"""Work off the runner's loop. A call's first ask starts it, a later one gives its reply or raises
what the station raised, and `finished` gives a done reply without sending anything. A model's call,
a backup's, and a launch's start never wait; any other module's call, a report, and an alert's send
wait a short grace. Each lane runs a small, fixed number at once, and one work never runs twice at
once."""

import threading
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from structlog.testing import capture_logs

from sds.identity_and_secrets import backup_call, deploy_call, launch_call, migrate_call
from sds.identity_and_secrets.landlord_migrate import MigrationRun
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.off_the_loop import (
    ALERTS,
    BACKUPS,
    DEPLOYS,
    MODEL_CALLS,
    MODULE_CALLS,
    RECORD_BACKUP,
    STARTS,
    Background,
    ReporterOffTheLoop,
    SenderOffTheLoop,
    StationOffTheLoop,
)
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModelCall, ModuleCall, Reply
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import work_name
from tests.identity_and_secrets.landlord.launch.conftest import ASKED

BY = Actor(ActorKind.MODULE, SECRET_STORE)
STARTED = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)


def asked(work="work-1", database="db-1", ask=None):
    ask = ask or backup_call.ask(
        database, backup_call.ask_id_of(work_name(work, STARTED), database)
    )
    call = ModuleCall(name="a backup", ask=ask, module=SECRET_STORE, may_act_on=("member-1",))
    return Asked(work=work, stage=Stage.RELEASE, round=1, call=call)


class Station:
    """Replies to each ask with its own text; `raises` raises in place of one reply."""

    def __init__(self):
        self.asked = []
        self.raises = None

    def call(self, given):
        self.asked.append(given)
        if self.raises is not None:
            error, self.raises = self.raises, None
            raise error
        return Reply(by=BY, data=given.call.ask)


class Held:
    """Starts nothing until a test runs what it was given."""

    def __init__(self):
        self.waiting = []

    def __call__(self, run):
        self.waiting.append(run)

    def finish(self):
        self.waiting.pop(0)()


@pytest.fixture
def station():
    return Station()


@pytest.fixture
def held():
    return Held()


@pytest.fixture
def off(station, held):
    return StationOffTheLoop(station, Background(start=held))


def test_a_backups_first_call_starts_it_off_the_loop_and_gives_no_reply(off, station, held):
    assert off.call(asked()) is None
    assert station.asked == []
    assert len(held.waiting) == 1


def test_once_done_the_next_call_gives_its_reply_without_asking_again(off, station, held):
    off.call(asked())
    held.finish()

    reply = off.call(asked())

    assert reply.data == asked().call.ask
    assert len(station.asked) == 1


def test_while_one_ask_is_in_flight_no_other_backup_is_started(off, station, held):
    off.call(asked())

    assert off.call(asked(work="work-2")) is None
    assert off.call(asked()) is None
    assert len(held.waiting) == 1
    held.finish()
    assert off.call(asked(work="work-2")) is None
    assert len(held.waiting) == 1


def test_what_the_station_raised_is_raised_at_the_next_call_and_then_asked_again(
    off, station, held
):
    station.raises = ConnectionError("made-up")
    off.call(asked())
    held.finish()

    with pytest.raises(ConnectionError):
        off.call(asked())
    assert off.call(asked()) is None
    assert len(held.waiting) == 1


def test_finished_gives_a_done_reply_and_never_sends(off, station, held):
    assert off.finished(asked()) is None
    off.call(asked())
    assert off.finished(asked()) is None
    held.finish()

    assert off.finished(asked()).data == asked().call.ask
    assert len(station.asked) == 1
    assert held.waiting == []


def test_a_migrations_run_goes_off_the_loop_as_a_backup_does(off, station, held):
    run = MigrationRun(
        app="app-1", database="db-1", command="migrate", commit="c" * 40, ask_id="migrate-1"
    )
    migrating = asked(ask=migrate_call.ask(run))

    assert off.call(migrating) is None
    assert off.call(asked()) is None
    held.finish()
    assert off.call(migrating).data == migrating.call.ask
    assert len(held.waiting) == 0 and len(station.asked) == 1


def start_call(work="work-1"):
    return asked(work=work, ask=launch_call.start_ask(replace(ASKED, work=work)))


def test_a_launchs_start_has_a_lane_of_its_own_and_never_waits(station, held):
    off = StationOffTheLoop(station, Background(start=held))

    assert off.call(asked()) is None
    assert off.call(start_call("work-2")) is None
    assert off.call(start_call("work-3")) is None
    assert station.asked == [] and len(held.waiting) == 2
    held.waiting.pop()()
    reply = off.finished(start_call("work-2"))
    assert reply is not None
    assert reply.data == start_call("work-2").call.ask
    assert off.call(start_call("work-3")) is None
    assert len(held.waiting) == 2


def test_starts_never_hold_up_another_modules_call(station, held):
    off = StationOffTheLoop(station, Background(start=held, grace=0))
    for number in range(MODULE_CALLS.most):
        off.call(start_call(f"starting-{number}"))

    for number in range(MODULE_CALLS.most):
        off.call(module_call(f"work-{number}"))

    assert len(held.waiting) == STARTS.most + MODULE_CALLS.most


def the_deploy_call(work="work-1"):
    call = ModuleCall(
        name="a deploy", ask=deploy_call.ask(f"app-{work}", "c" * 40), module=SECRET_STORE
    )
    return replace(asked(work=work), call=call)


def module_call(work="work-1", name="a restart"):
    return replace(
        asked(work=work, ask='{"resource": "app-1", "ask_id": "restart-1"}'),
        call=ModuleCall(name=name, ask='{"resource": "app-1"}', module=SECRET_STORE),
    )


def model_call(work="work-1", name="an attempt", cost_limit=5):
    call = ModelCall(name=name, ask="ask")
    return Asked(work=work, stage=Stage.MAKE, round=1, call=call, cost_limit=cost_limit)


def at_once(run):
    run()


def test_a_module_that_answers_within_the_grace_gives_its_reply_in_the_same_call(station):
    off = StationOffTheLoop(station, Background())

    reply = off.call(module_call())
    assert reply is not None
    assert reply.data == module_call().call.ask


def test_a_module_that_doesnt_answer_within_the_grace_gives_no_reply_yet(station, held):
    off = StationOffTheLoop(station, Background(start=held, grace=0))

    assert off.call(module_call()) is None
    held.finish()

    reply = off.call(module_call())
    assert reply is not None
    assert reply.data == module_call().call.ask
    assert len(station.asked) == 1


def test_a_model_that_answers_at_once_still_never_holds_the_call(station):
    off = StationOffTheLoop(station, Background(start=at_once))

    assert off.call(model_call()) is None
    assert off.call(model_call()) is not None


def test_a_model_call_asked_again_with_less_cost_left_is_the_same_call(station, held):
    off = StationOffTheLoop(station, Background(start=held))
    off.call(model_call(cost_limit=5))
    held.finish()

    assert off.call(model_call(cost_limit=1)) is not None
    assert len(station.asked) == 1


def test_one_work_never_runs_twice_at_once_even_for_another_call(station, held):
    off = StationOffTheLoop(station, Background(start=held, grace=0))
    off.call(model_call())

    assert off.call(model_call()) is None
    assert off.call(module_call()) is None
    assert len(held.waiting) == 1


@pytest.mark.parametrize(
    ("lane", "call"),
    [
        (MODEL_CALLS, model_call),
        (MODULE_CALLS, module_call),
        (BACKUPS, asked),
        (STARTS, start_call),
        (DEPLOYS, the_deploy_call),
    ],
)
def test_each_lane_starts_no_more_than_its_number_at_once(station, held, lane, call):
    off = StationOffTheLoop(station, Background(start=held, grace=0))

    for number in range(lane.most + 1):
        assert off.call(call(work=f"work-{number}")) is None

    assert len(held.waiting) == lane.most
    held.finish()
    off.call(call(work=f"work-{lane.most}"))
    assert len(held.waiting) == lane.most


def test_a_full_lane_doesnt_hold_another(station, held):
    background = Background(start=held, grace=0)
    off = StationOffTheLoop(station, background)
    for number in range(MODEL_CALLS.most):
        off.call(model_call(work=f"work-{number}"))

    off.call(module_call(work="work-other"))

    assert len(held.waiting) == MODEL_CALLS.most + 1


def test_what_is_raised_off_the_loop_is_logged_by_its_type_as_it_happens(off, station, held):
    station.raises = ConnectionError("zz-made-up")
    off.call(asked())
    with capture_logs() as logs:
        held.finish()

    [log] = logs
    assert log["error"] == "ConnectionError"
    assert "zz-made-up" not in str(logs)


class Reporter:
    def __init__(self):
        self.runs = []

    def report(self, now):
        self.runs.append(now)
        return (f"report {len(self.runs)}",)


def test_a_slow_reporter_gives_its_reports_at_the_next_pass_and_runs_one_at_a_time(held):
    reporter = Reporter()
    off = ReporterOffTheLoop(reporter, Background(start=held, grace=0))

    assert off.report(STARTED) == ()
    assert off.report(STARTED) == ()
    assert len(held.waiting) == 1
    held.finish()

    assert off.report(STARTED) == ("report 1",)
    assert held.waiting == []


def test_a_reporters_finished_run_is_given_once_and_starts_nothing(held):
    off = ReporterOffTheLoop(Reporter(), Background(start=held, grace=0))
    assert off.finished() == ()
    off.report(STARTED)
    held.finish()

    assert off.finished() == ("report 1",)
    assert off.finished() == ()
    assert held.waiting == []


class Hub:
    def __init__(self):
        self.sent = []

    def send(self, alert):
        self.sent.append(alert)
        return SendAnswer(Send.SENT, outcome="created", alert_id="alert-1")


ALERT = Alert(key="k", severity="critical", status="firing", title="t", message="m")


def test_an_alert_answered_within_the_grace_gives_its_answer():
    hub = Hub()

    assert SenderOffTheLoop(hub, Background()).send(ALERT).answer is Send.SENT
    assert hub.sent == [ALERT]


def test_a_slow_alert_is_known_to_be_sent_once_its_taken_and_isnt_sent_twice(held):
    hub = Hub()
    sender = SenderOffTheLoop(hub, Background(start=held, grace=0))

    assert sender.send(ALERT).answer is Send.COULDNT_SEND
    assert sender.send(ALERT).answer is Send.COULDNT_SEND
    held.finish()
    assert sender.send(ALERT).answer is Send.SENT
    assert hub.sent == [ALERT]

    # That answer is given once: raised again later, it's sent again.
    assert sender.send(ALERT).answer is Send.COULDNT_SEND
    held.finish()
    assert hub.sent == [ALERT, ALERT]


def test_a_slow_alerts_answer_isnt_given_once_another_alert_took_its_key(held):
    hub = Hub()
    sender = SenderOffTheLoop(hub, Background(start=held, grace=0))
    another = replace(ALERT, message="another")
    sender.send(ALERT)
    held.finish()
    sender.send(another)
    held.finish()

    assert sender.send(ALERT).answer is Send.COULDNT_SEND
    held.finish()
    assert hub.sent == [ALERT, another, ALERT]


def test_a_slow_alert_that_couldnt_be_sent_is_sent_again(held):
    class CantBeReached(Hub):
        def send(self, alert):
            super().send(alert)
            return SendAnswer(Send.COULDNT_SEND, reason="made-up")

    hub = CantBeReached()
    sender = SenderOffTheLoop(hub, Background(start=held, grace=0))
    sender.send(ALERT)
    held.finish()

    assert sender.send(ALERT).answer is Send.COULDNT_SEND
    held.finish()
    assert hub.sent == [ALERT, ALERT]


def test_a_slow_alert_that_alert_hub_refused_is_known_to_be_refused_and_isnt_sent_again(held):
    class Refuses(Hub):
        def send(self, alert):
            super().send(alert)
            return SendAnswer(Send.REFUSED, reason="made-up")

    hub = Refuses()
    sender = SenderOffTheLoop(hub, Background(start=held, grace=0))
    sender.send(ALERT)
    held.finish()

    answer = sender.send(ALERT)
    assert (answer.answer, answer.reason) == (Send.REFUSED, "made-up")
    assert hub.sent == [ALERT]


def test_a_reply_given_and_not_kept_is_given_again_and_the_station_isnt_asked_twice(
    off, station, held
):
    off.call(asked())
    held.finish()
    reply = off.call(asked())
    assert reply is not None

    assert off.call(asked()) is reply
    assert off.finished(asked()) is reply
    assert held.waiting == []


def test_a_reply_the_record_dealt_with_isnt_given_again_and_the_same_call_asks_anew(
    off, station, held
):
    off.call(asked())
    held.finish()
    assert off.call(asked()) is not None

    off.dealt_with(asked())

    assert off.finished(asked()) is None
    assert off.call(asked()) is None
    held.finish()
    assert off.call(asked()) is not None
    assert len(station.asked) == 2


def test_dealing_with_another_call_leaves_a_works_reply_kept(off, held):
    off.call(asked())
    held.finish()
    reply = off.call(asked())
    assert reply is not None

    off.dealt_with(asked(database="db-2"))

    assert off.call(asked()) is reply


def alert(key):
    return replace(ALERT, key=key)


def test_an_alert_that_finds_the_lane_full_is_sent_once_a_slot_is_free(held):
    hub = Hub()
    sender = SenderOffTheLoop(hub, Background(start=held, grace=0))
    for number in range(ALERTS.most):
        sender.send(alert(f"slow-{number}"))

    assert sender.send(alert("once")).answer is Send.COULDNT_SEND
    assert sender.send(alert("once")).answer is Send.COULDNT_SEND
    assert len(held.waiting) == ALERTS.most
    while held.waiting:
        held.finish()

    assert [each.key for each in hub.sent].count("once") == 1


def test_a_sender_that_raises_is_couldnt_send_by_the_errors_type():
    class Raising:
        def send(self, alert):
            raise OSError("zz-made-up")

    answer = SenderOffTheLoop(Raising(), Background()).send(ALERT)

    assert (answer.answer, answer.reason) == (Send.COULDNT_SEND, "the sender raised: OSError")


def test_finished_raises_what_the_station_raised_and_sends_nothing(off, station, held):
    station.raises = ConnectionError("made-up")
    off.call(asked())
    held.finish()

    with pytest.raises(ConnectionError):
        off.finished(asked())
    assert held.waiting == []


def test_a_call_is_under_way_until_its_done(off, held):
    assert off.under_way(asked()) is False
    off.call(asked())
    assert off.under_way(asked()) is True
    held.finish()
    assert off.under_way(asked()) is False


def test_by_default_the_ask_runs_on_a_thread_and_the_call_doesnt_wait_for_it(station):
    gate = threading.Event()
    answered = threading.Event()

    class Slow(Station):
        def call(self, given):
            gate.wait(5)
            reply = super().call(given)
            answered.set()
            return reply

    off = StationOffTheLoop(Slow(), Background())

    assert off.call(asked()) is None
    assert not answered.is_set()
    gate.set()
    assert answered.wait(5)


def test_a_start_that_raises_leaves_no_ask_in_flight(station):
    class FailsOnce(Held):
        def __call__(self, run):
            if not hasattr(self, "failed"):
                self.failed = True
                raise RuntimeError("made-up: no thread")
            super().__call__(run)

    start = FailsOnce()
    off = StationOffTheLoop(station, Background(start=start))

    with pytest.raises(RuntimeError):
        off.call(asked())
    assert off.call(asked()) is None
    assert len(start.waiting) == 1


def test_waiting_until_idle_waits_for_what_runs_and_for_every_queued_alert():
    hub, gate = Hub(), threading.Event()
    background = Background(grace=0)

    class Slow:
        def send(self, alert):
            assert gate.wait(5)
            return hub.send(alert)

    sender = SenderOffTheLoop(Slow(), background)
    keys = [f"alert-{number}" for number in range(ALERTS.most + 2)]
    for key in keys:
        sender.send(alert(key))
    waiting = threading.Thread(target=background.wait_until_idle)
    waiting.start()
    assert hub.sent == []

    gate.set()
    waiting.join(5)
    assert not waiting.is_alive()
    assert sorted(each.key for each in hub.sent) == keys


def test_the_records_backup_and_a_members_never_ask_at_once(held):
    background = Background(start=held, grace=0)
    background.ask(BACKUPS, "a work", "a member's", lambda: "stored")
    assert background.ask(RECORD_BACKUP, "a lane", "the record's", lambda: "stored") is None
    assert len(held.waiting) == 1
    held.finish()

    background.ask(RECORD_BACKUP, "a lane", "the record's", lambda: "stored")
    background.ask(BACKUPS, "a work", "another", lambda: "stored")
    assert len(held.waiting) == 1
