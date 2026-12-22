"""Rule 21, the record's part: a database that never answers, or a statement that never ends, is
an error at a time limit, and the record works again after it."""

import socket
import threading
import time

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from sds.record import engine as engine_module
from sds.record.engine import open_engine
from tests.fakes.slow_server.conftest import ADDRESS, Beating, SlowServer

LIMIT = 2
SOON = 10.0


def test_rule_21_a_database_that_never_answers_is_an_error_at_the_connect_limit():
    with SlowServer() as server, Beating() as beating:
        engine = open_engine(
            f"postgresql://someone@{ADDRESS}:{server.port}/sds_test_nothing", connect_limit=LIMIT
        )
        start = time.monotonic()
        with pytest.raises(OperationalError):
            engine.connect()
        assert LIMIT <= time.monotonic() - start < SOON
    assert beating.longest < LIMIT


def test_rule_21_a_statement_is_stopped_at_its_limit_and_the_next_one_runs(database):
    engine = open_engine(database.address("running"), statement_limit=1)
    start = time.monotonic()
    with engine.connect() as connection:
        with pytest.raises(OperationalError):
            connection.execute(text("SELECT pg_sleep(60)"))
    assert 1 <= time.monotonic() - start < SOON
    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar() == 1
    engine.dispose()


def test_rule_21_a_database_gone_silent_is_given_up_on_and_connected_to_again(
    database, monkeypatch
):
    monkeypatch.setattr(engine_module, "SILENT_FOR", 0)
    with Relay(database.server.url) as relay, Beating() as beating:
        url = database.server.url.set(
            host=ADDRESS,
            port=relay.port,
            database=database.name,
            username=database.server.running,
            password=None,
        )
        engine = open_engine(url.render_as_string(), connect_limit=LIMIT, statement_limit=1)
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar() == 1
            relay.silent.set()
            start = time.monotonic()
            with pytest.raises(OperationalError):
                connection.execute(text("SELECT 2"))
            assert time.monotonic() - start < SOON
        relay.silent.clear()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 3")).scalar() == 3
        engine.dispose()
    assert beating.longest < LIMIT


class Relay:
    """Passes bytes between the engine and the database, and drops them while it's `silent`."""

    def __init__(self, url):
        self._to = (url.host, url.port or 5432)
        self.silent = threading.Event()
        self._listening = socket.create_server((ADDRESS, 0))
        self.port = self._listening.getsockname()[1]

    def __enter__(self):
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def __exit__(self, *_):
        self._listening.close()

    def _accept(self):
        while True:
            try:
                near, _ = self._listening.accept()
            except OSError:
                return  # The test closed the relay.
            far = socket.create_connection(self._to)
            for one, other in ((near, far), (far, near)):
                threading.Thread(target=self._pass, args=(one, other), daemon=True).start()

    def _pass(self, one, other):
        try:
            while given := one.recv(65536):
                if not self.silent.is_set():
                    other.sendall(given)
            other.shutdown(socket.SHUT_WR)
        except OSError:
            return  # One end closed.
