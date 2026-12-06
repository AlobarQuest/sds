"""The server error's answer: an exception nothing else answers becomes a 500 in the one error shape
and one log line naming its type, and is never raised on. `after`, when given, gets what's kept of
it once the 500 is sent, or couldn't be.

Each application here is FastAPI's, with the request id's middleware outside the answer, as the
instance and Change Manager mount it.
"""

import asyncio
import re

import pytest
from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from sds.instance.web.request_ids import HEADER, BindRequestId, refuse_every_given_id
from sds.instance.web.server_error_answer import (
    OTHER_METHOD,
    UNMATCHED,
    ServerError,
    ServerErrorAnswer,
)

TEXT = "made-up failure text"


class Failing(Exception):
    """What a test route raises."""


class Recorded:
    """An `after` that keeps each `ServerError` it's given."""

    def __init__(self):
        self.given = []

    async def __call__(self, fault):
        self.given.append(fault)


def failing_application(after=None):
    application = FastAPI()

    @application.get("/boom")
    def boom():
        raise Failing(TEXT)

    @application.get("/items/{name}")
    def item(name: str):
        raise Failing(TEXT)

    @application.get("/fine")
    def fine():
        return {"fine": True}

    @application.get("/stream")
    def stream():
        def chunks():
            yield b"started"
            raise Failing(TEXT)

        return StreamingResponse(chunks())

    application.add_middleware(ServerErrorAnswer, after=after)
    application.add_middleware(BindRequestId)
    application.add_middleware(
        CorrelationIdMiddleware, header_name=HEADER, validator=refuse_every_given_id
    )
    return application


@pytest.fixture
def after():
    return Recorded()


@pytest.fixture(params=["no after", "an after"])
def client(request, after):
    """The test client raises what the application raises, so a 500 means nothing was raised on."""
    return TestClient(failing_application(after if request.param == "an after" else None))


def server_error_lines(out):
    return [line for line in out.splitlines() if "server error" in line]


def test_an_unhandled_error_gives_the_one_error_shape_with_the_request_id(client):
    response = client.get("/boom")
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "the server couldn't complete this request; quote the request id when "
            "you report it",
            "request_id": response.headers[HEADER],
        }
    }
    assert "Failing" not in response.text
    assert TEXT not in response.text


@pytest.mark.parametrize(("path", "route"), [("/boom", "/boom"), ("/items/a", "/items/{name}")])
def test_the_log_line_names_the_type_the_route_template_and_the_method(client, capsys, path, route):
    response = client.get(path)
    [line] = server_error_lines(capsys.readouterr().out)
    assert "error_type=Failing" in line
    assert f"route={route}" in line
    assert "method=GET" in line
    assert f"request_id={response.headers[HEADER]}" in line
    assert TEXT not in line


def test_an_unmatched_route_and_another_method_are_named_by_the_closed_words(after, capsys):
    async def raising(scope, receive, send):
        raise Failing(TEXT)

    async def receive():
        return {"type": "http.request", "body": b""}

    sent = []

    async def send(message):
        sent.append(message)

    answer = ServerErrorAnswer(raising, after=after)
    scope = {"type": "http", "method": "BREW", "path": "/x", "headers": []}
    asyncio.run(answer(scope, receive, send))
    assert sent[0]["status"] == 500
    [line] = server_error_lines(capsys.readouterr().out)
    assert f"route={UNMATCHED}" in line
    assert f"method='{OTHER_METHOD}'" in line
    assert "BREW" not in line
    [fault] = after.given
    assert (fault.method, fault.route) == (OTHER_METHOD, UNMATCHED)


@pytest.mark.parametrize("path", ["/fine", "/nothing-here"])
def test_a_success_or_a_404_logs_no_server_error_and_calls_no_after(after, capsys, path):
    response = TestClient(failing_application(after)).get(path)
    assert response.status_code in {200, 404}
    assert server_error_lines(capsys.readouterr().out) == []
    assert after.given == []


def test_an_error_after_the_response_started_sends_nothing_more_and_still_logs(after, capsys):
    response = TestClient(failing_application(after)).get("/stream")
    assert response.status_code == 200
    assert response.content == b"started"
    [line] = server_error_lines(capsys.readouterr().out)
    assert "error_type=Failing" in line
    assert len(after.given) == 1


def test_after_gets_one_server_error_with_the_method_route_type_and_request_id(after):
    response = TestClient(failing_application(after)).get("/items/a")
    assert after.given == [ServerError("GET", "/items/{name}", "Failing", response.headers[HEADER])]


def test_when_the_500_cant_be_sent_the_sends_error_goes_on_unchained_after_after(after):
    async def raising(scope, receive, send):
        raise Failing(TEXT)

    async def broken_send(message):
        raise OSError("made-up: the connection is gone")

    async def receive():
        return {"type": "http.disconnect"}

    answer = ServerErrorAnswer(raising, after=after)
    scope = {"type": "http", "method": "GET", "path": "/x", "headers": []}
    with pytest.raises(OSError) as raised:
        asyncio.run(answer(scope, receive, broken_send))
    assert raised.value.__context__ is None
    assert raised.value.__cause__ is None
    assert TEXT not in str(raised.value)
    assert len(after.given) == 1


def test_a_scope_that_isnt_http_passes_straight_through(after):
    seen = []

    async def raising(scope, receive, send):
        seen.append(scope["type"])
        raise Failing(TEXT)

    async def receive():
        return {"type": "lifespan.startup"}

    async def send(message):
        raise AssertionError("nothing is sent for a scope that isn't http")

    answer = ServerErrorAnswer(raising, after=after)
    with pytest.raises(Failing):
        asyncio.run(answer({"type": "lifespan"}, receive, send))
    assert seen == ["lifespan"]
    assert after.given == []


def test_the_request_id_in_the_body_is_one_this_application_made(client):
    response = client.get("/boom", headers={HEADER: "a" * 32})
    assert re.fullmatch(r"[0-9a-f]{32}", response.json()["error"]["request_id"])
    assert response.json()["error"]["request_id"] != "a" * 32
