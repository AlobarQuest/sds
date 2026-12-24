"""The web application under test, with routes that fail on purpose, and the record's database.

The alert sender is the instance's conftest's: the real sender over the outbound guard, with a
made-up alert-hub in place of the HTTPS sender. Nothing here reaches alert-hub, and every value is
made up.

The database fixtures are the record's own, from `tests/record/conftest.py`, loaded from that file
so that they have one home. Ready's tests use the running part's engine.

The client's paths need a login checker, Change Manager's credential check, a record, the client's
members, and a clock; the Warden's path needs the Warden's login checker and the same credential,
record, and clock. Here each is one that these tests never reach: checkers that refuse every token,
a credential made when the tests run, a record in memory, and members that can't be read.
`client_paths/conftest.py` and `wardens_paths/conftest.py` give the ones their tests use.

The failing routes can also stand behind the server error's answer alone, with no alarm.
"""

import importlib.util
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.heartbeat import SetUp
from sds.identity_and_secrets.login_tokens import Checked, Refusal, TokenAnswer
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance.runner_health import Look, RunnerState
from sds.instance.web.application import web_application
from sds.instance.web.request_ids import HEADER, BindRequestId, refuse_every_given_id
from sds.instance.web.server_error_answer import ServerErrorAnswer
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from sds.propose.draft_tries import MOST_TRIES
from sds.record.onboardings import Onboardings
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord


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


# A runner whose passes finish, with no lanes.
LOOK = Look(RunnerState.IN_TIME, {}, Switch.CLEAR, Result("alerts", Answer.PASSED))


class RefusesEveryToken:
    def check(self, token):
        return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)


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


def answer_only_application(message, after=None):
    """The failing routes behind the server error's answer alone, with no alarm, inside the request
    id's middleware, as Change Manager mounts it."""
    application = FastAPI()
    add_failing_routes(application, message)
    application.add_middleware(ServerErrorAnswer, after=after)
    application.add_middleware(BindRequestId)
    application.add_middleware(
        CorrelationIdMiddleware, header_name=HEADER, validator=refuse_every_given_id
    )
    return application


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
def credential_text():
    """Change Manager's credential, made when the tests run, so no file holds it."""
    return f"made-up-credential-{secrets.token_hex(16)}"


@pytest.fixture
def credential(credential_text):
    return ChangeManagerCredential([fingerprint_of(credential_text)])


@pytest.fixture
def checker():
    return RefusesEveryToken()


@pytest.fixture
def wardens_checker():
    return RefusesEveryToken()


@pytest.fixture
def record():
    return InMemoryRecord()


@pytest.fixture
def members():
    return lambda: Unread("these tests read no members")


@pytest.fixture
def onboardings():
    """The client's onboardings, on a member record in memory that holds none."""
    member_record = InMemoryMemberRecord()
    return Onboardings("client-unused", member_record, member_record)


@pytest.fixture
def clock():
    return lambda: datetime.now(UTC)


@pytest.fixture
def limits():
    return TimeLimits({stage: timedelta(hours=1) for stage in Stage})


@pytest.fixture
def path_inputs(checker, wardens_checker, credential, record, members, onboardings, clock, limits):
    """The client's paths' and the Warden's path's inputs, by the factory's names for them."""
    return {
        "checker": checker,
        "wardens_checker": wardens_checker,
        "credential": credential,
        "record": record,
        "members": members,
        "onboardings": onboardings,
        "clock": clock,
        "limits": limits,
        "draft_tries": MOST_TRIES,
        "alerts": lambda: Result("alerts", Answer.PASSED),
        "runner": lambda: LOOK,
        "heartbeat": lambda: SetUp.SET_UP,
    }


@pytest.fixture
def application(sender, error_setup, message, unused_engine, path_inputs):
    application = web_application(BUILD, unused_engine, sender, error_setup, **path_inputs)
    add_failing_routes(application, message)
    return application


@pytest.fixture
def client(application):
    """The test client raises what the application raises, so a test sees one that escaped."""
    return TestClient(application)


@pytest.fixture
def client_with(sender, message, unused_engine, path_inputs):
    """A client for an application with this setup for its alerts."""

    def client_for(setup):
        application = web_application(BUILD, unused_engine, sender, setup, **path_inputs)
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
def ready_client(sender, error_setup, path_inputs):
    """A client for an application on this engine, running this build."""

    def client_for(engine, build=BUILD):
        return TestClient(web_application(build, engine, sender, error_setup, **path_inputs))

    return client_for
