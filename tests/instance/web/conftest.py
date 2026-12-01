"""The web application under test, with routes that fail on purpose, and the record's database.

The alert sender is the instance's conftest's: the real sender over the outbound guard, with a
made-up alert-hub in place of the HTTPS sender. Nothing here reaches alert-hub, and every value is
made up.

The database fixtures are the record's own, from `tests/record/conftest.py`, loaded from that file
so that they have one home. Ready's tests use the running part's engine.
"""

import importlib.util
from pathlib import Path

import pytest
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from sds.instance.web.application import web_application


def _record_fixtures():
    path = Path(__file__).parents[2] / "record" / "conftest.py"
    spec = importlib.util.spec_from_file_location("record_fixtures_for_web", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_record = _record_fixtures()
server = _record.server
database = _record.database
new_database = _record.new_database

BUILD = "build-a1"
UNUSED_DATABASE = "postgresql+psycopg://unused.example.test/sds_test_unused"


class ErrorSetup:
    """The caller's part: a key and a severity from the route template and the type name alone.
    A template's braces aren't a key's characters, so they're left out."""

    def key(self, route, error_type):
        return f"sds:server-error:{route.replace('{', '').replace('}', '')}:{error_type}"

    def severity(self, route, error_type):
        return "critical"


class BrokenSetup:
    def key(self, route, error_type):
        raise LookupError("no key for this route")

    def severity(self, route, error_type):
        return "critical"


class Failing(Exception):
    """What a test route raises. Its message is what the test gives it."""


def add_failing_routes(application, message):
    @application.get("/boom")
    def boom():
        raise Failing(message)

    @application.get("/items/{name}")
    def item(name: str):
        raise Failing(message)

    @application.get("/takes-a-number")
    def takes_a_number(n: int):
        return {"n": n}

    @application.get("/stream")
    def stream():
        def chunks():
            yield b"started"
            raise Failing(message)

        return StreamingResponse(chunks())


@pytest.fixture
def error_setup():
    return ErrorSetup()


@pytest.fixture
def message():
    """The failing routes' message. A test that needs a secret's shape in it replaces this."""
    return "made-up failure"


@pytest.fixture
def unused_engine():
    """An engine that's never opened: these tests don't reach ready."""
    return create_engine(UNUSED_DATABASE)


@pytest.fixture
def application(sender, error_setup, message, unused_engine):
    application = web_application(BUILD, unused_engine, sender, error_setup)
    add_failing_routes(application, message)
    return application


@pytest.fixture
def client(application):
    """The test client raises what the application raises, so a test sees one that escaped."""
    return TestClient(application)


@pytest.fixture
def client_with(sender, message, unused_engine):
    """A client for an application with this setup for its alerts."""

    def client_for(setup):
        application = web_application(BUILD, unused_engine, sender, setup)
        add_failing_routes(application, message)
        return TestClient(application)

    return client_for


@pytest.fixture
def broken_setup():
    return BrokenSetup()


@pytest.fixture
def body():
    """The error object of a response's body."""

    def error_of(response):
        assert response.headers["content-type"] == "application/json"
        whole = response.json()
        assert set(whole) == {"error"}
        return whole["error"]

    return error_of


@pytest.fixture
def ready_client(sender, error_setup):
    """A client for an application on this engine, running this build."""

    def client_for(engine, build=BUILD):
        return TestClient(web_application(build, engine, sender, error_setup))

    return client_for
