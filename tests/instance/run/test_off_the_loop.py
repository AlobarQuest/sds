"""A backup's ask, a migrations' run's ask, and a launch's start go to the secret store station off
the runner's loop, at most one backup or run and one start in flight for the instance: its first
call starts it and gives no reply, a later call gives its reply or raises what the station raised,
and `finished` gives a done reply without sending anything. Every other ask goes to the station as
it is."""

import threading
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets import backup_call, launch_call, migrate_call
from sds.identity_and_secrets.landlord_migrate import MigrationRun
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.off_the_loop import BackupsOffTheLoop
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply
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
    return BackupsOffTheLoop(station, start=held)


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


def test_finished_gives_a_done_reply_once_and_never_sends(off, station, held):
    assert off.finished(asked()) is None
    off.call(asked())
    assert off.finished(asked()) is None
    held.finish()

    assert off.finished(asked()).data == asked().call.ask
    assert off.finished(asked()) is None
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


def test_a_launchs_start_goes_off_the_loop_and_a_backup_in_flight_never_holds_it_back(
    off, station, held
):
    starting = asked(ask=launch_call.start_ask(ASKED))
    another = asked(work="work-2", ask=launch_call.start_ask(replace(ASKED, work="work-2")))

    assert off.call(asked()) is None
    assert off.call(starting) is None
    assert off.call(another) is None
    assert station.asked == [] and len(held.waiting) == 2
    held.waiting.pop()()
    assert off.finished(starting).data == starting.call.ask
    assert off.call(another) is None
    assert len(held.waiting) == 2


def test_any_other_ask_goes_to_the_station_as_it_is(off, station, held):
    other = asked(ask='{"resource": "app-1", "ask_id": "restart-1"}')

    assert off.call(other).data == other.call.ask
    assert off.finished(other) is None
    assert held.waiting == []


def test_by_default_the_ask_runs_on_a_thread_and_the_call_doesnt_wait_for_it(station):
    gate = threading.Event()
    answered = threading.Event()

    class Slow(Station):
        def call(self, given):
            gate.wait(5)
            reply = super().call(given)
            answered.set()
            return reply

    off = BackupsOffTheLoop(Slow())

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
    off = BackupsOffTheLoop(station, start=start)

    with pytest.raises(RuntimeError):
        off.call(asked())
    assert off.call(asked()) is None
    assert len(start.waiting) == 1
