"""Rule 23, the web application's part: nothing an exception said leaves the server-error alarm,
or the server error's answer it's built on.

An exception's text can hold a secret, so each test's route raises one whose message holds a
secret's shape, from `sds.record.secret_samples`, joined from pieces when the tests run. The shape
must reach no response, alert, or log line, and no traceback is written anywhere.
"""

import logging

import pytest
from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sds.instance.web.request_ids import HEADER, BindRequestId, refuse_every_given_id
from sds.instance.web.server_error_answer import ServerErrorAnswer
from sds.record.secret_samples import SECRET_SAMPLES
from tests.instance.web.conftest import add_failing_routes

SHAPES = range(len(SECRET_SAMPLES))
NAMES = [kind for kind, _ in SECRET_SAMPLES]


@pytest.fixture(params=SHAPES, ids=NAMES)
def sample(request):
    return SECRET_SAMPLES[request.param][1]


@pytest.fixture
def message(sample):
    return f"postgresql://someone:{sample}@db.example.test/record"


def everything_written(response, hub, capsys, caplog):
    captured = capsys.readouterr()
    return "\n".join(
        [
            response.text,
            str(response.headers),
            repr(hub.sent),
            captured.out,
            captured.err,
            caplog.text,
        ]
    )


@pytest.mark.parametrize("path", ["/boom", "/items/a", "/stream"])
def test_rule_23_an_exceptions_secret_reaches_no_body_alert_or_log(
    client, hub, capsys, caplog, sample, path
):
    caplog.set_level(logging.DEBUG)
    response = client.get(path)
    written = everything_written(response, hub, capsys, caplog)
    assert sample not in written
    assert "someone" not in written
    assert "Traceback" not in written
    [sent] = hub.sent
    assert "Failing" in sent["title"]


def test_rule_23_the_log_line_names_the_type_and_the_request(client, body, capsys, sample):
    request_id = body(client.get("/boom"))["request_id"]
    out = capsys.readouterr().out
    [line] = [line for line in out.splitlines() if "server error " in line and "alert" not in line]
    assert "error_type=Failing" in line
    assert f"request_id={request_id}" in line
    assert sample not in out


def test_rule_23_the_body_names_no_type_and_no_text(client, body, sample):
    error = body(client.get("/boom"))
    assert set(error) == {"code", "message", "request_id"}
    assert "Failing" not in str(error)
    assert sample not in str(error)


def test_rule_23_a_secret_in_the_callers_request_id_is_never_used(client, capsys, sample):
    response = client.get("/boom", headers={"X-Request-ID": sample})
    assert sample not in response.text
    assert sample not in str(response.headers)
    assert sample not in capsys.readouterr().out


def test_rule_23_a_secret_in_a_refused_requests_input_isnt_repeated(client, body, sample):
    response = client.get("/takes-a-number", params={"n": sample})
    assert response.status_code == 422
    assert sample not in response.text
    assert body(response)["code"] == "invalid_request"


# The server error's answer alone, with no alarm around it: what Change Manager mounts.


class NoAlertHub:
    """`everything_written` reads an alert-hub's sent alerts; the answer alone has no sender."""

    sent = ()


def answer_only_application(message):
    application = FastAPI()
    add_failing_routes(application, message)
    application.add_middleware(ServerErrorAnswer)
    application.add_middleware(BindRequestId)
    application.add_middleware(
        CorrelationIdMiddleware, header_name=HEADER, validator=refuse_every_given_id
    )
    return application


@pytest.mark.parametrize("path", ["/boom", "/items/a", "/stream"])
def test_rule_23_the_answer_alone_lets_no_exceptions_secret_reach_a_reply_or_log(
    message, capsys, caplog, sample, path
):
    caplog.set_level(logging.DEBUG)
    response = TestClient(answer_only_application(message)).get(path)
    written = everything_written(response, NoAlertHub(), capsys, caplog)
    assert sample not in written
    assert "someone" not in written
    assert "Traceback" not in written
    # The positive control: the line was written, so the absences above mean something.
    assert "error_type=Failing" in written
    assert response.headers[HEADER] in written
