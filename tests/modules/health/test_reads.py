"""The health read: one GET to the app's host and path, and passed on 200, failed on any other
status, or couldn't check with a reason."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import ATTEMPTS, Reply
from sds.modules.health.reader import HealthReader
from tests.modules.health.conftest import HOST, MARKER, PATH, TIMEOUT, UNPARSEABLE


def test_a_200_is_passed_and_the_get_goes_with_no_credential(reader, app):
    answer = reader.read()
    assert answer.answer is Answer.PASSED
    assert answer.reason == ""
    [sent] = app.sent
    assert (sent.method, sent.host, sent.path, sent.query) == ("GET", HOST, PATH, "")
    assert sent.body is None
    assert sent.timeout == TIMEOUT
    assert sent.headers.get("User-Agent")
    assert not any(name.lower() == "authorization" for name in sent.headers)


@pytest.mark.parametrize("body", [UNPARSEABLE, b"", b'{"status": "down"}', b"<html>sick</html>"])
def test_a_200_is_passed_whatever_its_body_holds(reader, app, body):
    app.answer(Reply(200, body))
    assert reader.read().answer is Answer.PASSED


@pytest.mark.parametrize("status", [500, 404, 201, 204, 401, 418])
def test_any_other_status_is_failed_naming_it_tried_once(reader, app, status):
    app.answer(Reply(status, UNPARSEABLE))
    answer = reader.read()
    assert answer.answer is Answer.FAILED
    assert str(status) in answer.reason
    assert MARKER not in answer.reason
    assert len(app.sent) == 1


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_failed_naming_its_status_and_never_followed(reader, app, status):
    app.answer(Reply(status, UNPARSEABLE))
    answer = reader.read()
    assert answer.answer is Answer.FAILED
    assert str(status) in answer.reason
    assert len(app.sent) == 1


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_status_the_guard_gives_back_after_its_tries_is_failed(reader, app, waits, status):
    app.answer(Reply(status, UNPARSEABLE))
    answer = reader.read()
    assert answer.answer is Answer.FAILED
    assert str(status) in answer.reason
    # The guard tried the GET again; the read adds no tries of its own.
    assert len(app.sent) == ATTEMPTS
    assert len(waits) == ATTEMPTS - 1


def test_a_gateway_error_then_200_is_passed(reader, app):
    app.answer(Reply(503, b""), Reply(200, b""))
    assert reader.read().answer is Answer.PASSED
    assert len(app.sent) == 2


def test_a_guard_that_refuses_sends_nothing_and_is_couldnt_check(outbound, app):
    # A path of the guard's shape whose dot segment resolves to another path: the permit is asked
    # about the resolved path, which isn't the reader's, so the guard refuses before sending.
    reader = HealthReader(HOST, "/status/../api/health", outbound, timeout=TIMEOUT)
    answer = reader.read()
    assert answer.answer is Answer.COULDNT_CHECK
    assert "permit refuses" in answer.reason
    assert app.sent == []


def test_no_answer_from_the_network_is_couldnt_check_naming_the_errors_type(reader, app):
    app.raises = TimeoutError("made-up text from the network")
    answer = reader.read()
    assert answer.answer is Answer.COULDNT_CHECK
    assert "TimeoutError" in answer.reason
    assert "made-up text" not in answer.reason
    assert len(app.sent) == ATTEMPTS


@pytest.mark.parametrize("reply", [Reply(99, b""), Reply(600, b""), None])
def test_a_reply_that_isnt_one_is_couldnt_check(reader, app, reply):
    app.answer(reply)
    assert reader.read().answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize(
    "host",
    ["", "App.example.test", "app.example.test:8443", "localhost", "https://app.example.test", 7],
)
def test_a_host_of_another_shape_is_refused_at_construction(outbound, host):
    with pytest.raises(ValueError):
        HealthReader(host, PATH, outbound, timeout=TIMEOUT)


@pytest.mark.parametrize(
    "path", ["", "api/health", "/api/health?full=1", "/api/health#top", "/a b", None]
)
def test_a_path_of_another_shape_is_refused_at_construction(outbound, path):
    with pytest.raises(ValueError):
        HealthReader(HOST, path, outbound, timeout=TIMEOUT)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True, "5"])
def test_a_timeout_of_another_shape_is_refused_at_construction(outbound, timeout):
    with pytest.raises(ValueError):
        HealthReader(HOST, PATH, outbound, timeout=timeout)
