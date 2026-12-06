"""The server error's answer: an exception nothing else answers becomes a 500 in the one error shape
and one log line naming its type, and is never raised on. `after`, when given, gets what's kept of
it once the 500 is sent, or couldn't be.

Each application is the web conftest's failing routes behind the answer alone, with the request
id's middleware outside it, as Change Manager mounts it. Each case runs with no `after` and with
one that records what it's given.
"""

import asyncio
import re

import pytest
from fastapi.testclient import TestClient

from sds.instance.web.request_ids import HEADER
from sds.instance.web.server_error_answer import (
    OTHER_METHOD,
    UNMATCHED,
    ServerError,
    ServerErrorAnswer,
)
from tests.instance.web.conftest import Failing, answer_only_application

TEXT = "made-up failure text"


class Recorded:
    """An `after` that keeps each `ServerError` it's given."""

    def __init__(self):
        self.given = []

    async def __call__(self, fault):
        self.given.append(fault)


@pytest.fixture(params=["no after", "an after"])
def after(request):
    """A recording `after`, or None."""
    return Recorded() if request.param == "an after" else None


def given(after):
    """What `after` was given; with no `after`, nothing."""
    return [] if after is None else after.given


@pytest.fixture
def client(after):
    """The test client raises what the application raises, so a 500 means nothing was raised on."""
    return TestClient(answer_only_application(TEXT, after))


def server_error_lines(out):
    return [line for line in out.splitlines() if "server error" in line]


async def raising(scope, receive, send):
    raise Failing(TEXT)


async def receive():
    return {"type": "http.request", "body": b""}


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


def test_the_request_id_in_the_body_is_one_this_application_made(client):
    response = client.get("/boom", headers={HEADER: "a" * 32})
    request_id = response.json()["error"]["request_id"]
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    assert request_id != "a" * 32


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
    sent = []

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "BREW", "path": "/x", "headers": []}
    asyncio.run(ServerErrorAnswer(raising, after=after)(scope, receive, send))
    assert sent[0]["status"] == 500
    [line] = server_error_lines(capsys.readouterr().out)
    assert f"route={UNMATCHED}" in line
    assert f"method='{OTHER_METHOD}'" in line
    assert "BREW" not in line
    assert [(fault.method, fault.route) for fault in given(after)] == (
        [] if after is None else [(OTHER_METHOD, UNMATCHED)]
    )


@pytest.mark.parametrize(("path", "status"), [("/takes-a-number?n=1", 200), ("/nothing-here", 404)])
def test_a_success_or_a_404_logs_no_server_error_and_calls_no_after(
    client, after, capsys, path, status
):
    assert client.get(path).status_code == status
    assert server_error_lines(capsys.readouterr().out) == []
    assert given(after) == []


def test_an_error_after_the_response_started_sends_nothing_more_and_still_logs(
    client, after, capsys
):
    response = client.get("/stream")
    assert response.status_code == 200
    assert response.content == b"started"
    [line] = server_error_lines(capsys.readouterr().out)
    assert "error_type=Failing" in line
    assert len(given(after)) == (0 if after is None else 1)


def test_after_gets_one_server_error_with_the_method_route_type_and_request_id():
    after = Recorded()
    response = TestClient(answer_only_application(TEXT, after)).get("/items/a")
    assert after.given == [ServerError("GET", "/items/{name}", "Failing", response.headers[HEADER])]


def test_when_the_500_cant_be_sent_the_sends_error_goes_on_unchained(after):
    async def broken_send(message):
        raise OSError("made-up: the connection is gone")

    answer = ServerErrorAnswer(raising, after=after)
    scope = {"type": "http", "method": "GET", "path": "/x", "headers": []}
    with pytest.raises(OSError) as raised:
        asyncio.run(answer(scope, receive, broken_send))
    assert raised.value.__context__ is None
    assert raised.value.__cause__ is None
    assert TEXT not in str(raised.value)
    assert len(given(after)) == (0 if after is None else 1)


def test_a_scope_that_isnt_http_passes_straight_through(after):
    seen = []

    async def raising_once_seen(scope, receive, send):
        seen.append(scope["type"])
        raise Failing(TEXT)

    async def send(message):
        raise AssertionError("nothing is sent for a scope that isn't http")

    answer = ServerErrorAnswer(raising_once_seen, after=after)
    with pytest.raises(Failing):
        asyncio.run(answer({"type": "lifespan"}, receive, send))
    assert seen == ["lifespan"]
    assert given(after) == []
