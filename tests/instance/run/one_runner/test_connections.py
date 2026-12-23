"""The runner's loop never waits out the read of the record's password: a connection it needs is
opened off the loop, and a pass that finds none open yet is left for a later one."""

import threading

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from structlog.testing import capture_logs

from sds.instance import off_the_loop, outside
from sds.instance.off_the_loop import (
    Background,
    ConnectionsOffTheLoop,
    NotConnectedYetError,
    the_loop,
)
from sds.instance.outside_settings import RECORD_DATABASE, RECORD_HOST, RECORD_PORT
from sds.instance.runner import Runner
from sds.instance.the_instances_settings import read_the_instances_settings


class Slow:
    def __init__(self, settings, role):
        self.gate = threading.Event()
        self.readers = []
        self.engine = outside.record_engine(settings, role, self.put_password)

    def put_password(self, parameters):
        self.readers.append(threading.current_thread())
        assert self.gate.wait(20)


@pytest.fixture
def slow(database, values, tmp_path, monkeypatch):
    """The record's engine, whose password read waits for `slow.gate`, with no grace; and the
    threads that read it."""
    monkeypatch.setattr(outside, "Background", lambda: Background(grace=0))
    url = make_url(database.address("running"))
    names = values | {
        RECORD_HOST.name: f'"{url.host}"',
        RECORD_PORT.name: str(url.port or 5432),
        RECORD_DATABASE.name: f'"{url.database}"',
    }
    path = tmp_path / "configuration.toml"
    path.write_text("".join(f"{name} = {value}\n" for name, value in names.items()))

    made = Slow(read_the_instances_settings(path), database.server.running)
    yield made
    made.gate.set()
    made.engine.dispose()


def one(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar_one()


def test_the_loop_doesnt_wait_for_a_slow_password_and_gets_the_connection_once_its_open(slow):
    with the_loop():
        with pytest.raises(NotConnectedYetError):
            one(slow.engine)
        with pytest.raises(NotConnectedYetError):
            one(slow.engine)
        [reader] = slow.readers
        assert reader is not threading.current_thread()

        slow.gate.set()
        reader.join(20)
        assert one(slow.engine) == 1
    assert slow.readers == [reader]


def test_any_other_thread_opens_its_own(slow):
    slow.gate.set()
    assert one(slow.engine) == 1
    assert slow.readers == [threading.current_thread()]


def test_what_opening_raised_is_raised_on_the_loop():
    def refused():
        raise OSError("made-up")

    with the_loop(), pytest.raises(OSError, match="made-up"):
        ConnectionsOffTheLoop(Background()).opened(refused)


def test_a_connection_that_waited_too_long_is_closed_and_another_opened(monkeypatch):
    class Connection:
        closed = False

        def close(self):
            self.closed = True

    waiting, made = [], []

    def open_one():
        made.append(Connection())
        return made[-1]

    now = [0.0]
    monkeypatch.setattr(off_the_loop.time, "monotonic", lambda: now[0])
    opener = ConnectionsOffTheLoop(Background(start=waiting.append, grace=0))
    with the_loop():
        with pytest.raises(NotConnectedYetError):
            opener.opened(open_one)
        waiting.pop()()
        now[0] = off_the_loop.KEPT_FOR + 1
        with pytest.raises(NotConnectedYetError):
            opener.opened(open_one)
        waiting.pop()()
        assert opener.opened(open_one) is made[1]
    assert [connection.closed for connection in made] == [True, False]


def test_a_pass_with_no_connection_yet_is_left_for_a_later_one_with_no_alert(wired, clock, hub):
    answers = iter([NotConnectedYetError(), None])

    def connected():
        answer = next(answers)
        if answer is not None:
            raise answer

    passes = []

    def wait(seconds):
        # The path's check is resolved, and raises nothing.
        passes.append([alert for alert in hub.sent if alert["status"] == "firing"])
        return len(passes) == 2

    with capture_logs() as logs:
        Runner(wired, clock, wait=wait, connected=connected).run(threading.Event())

    assert passes[0] == []
    assert [log["event"] for log in logs].count("a pass ran") == 1
