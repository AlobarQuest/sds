"""The running-commit read: one GET to the app's host and path, and the commit it reports, or
couldn't check with a reason."""

import pytest

from sds.identity_and_secrets.outbound import ATTEMPTS
from sds.modules.running_commit.answers import Report
from sds.modules.running_commit.reader import RunningCommitReader
from tests.modules.running_commit.conftest import (
    COMMIT,
    HOST,
    PATH,
    TIMEOUT,
    reply_with,
    running,
)


def test_a_commit_the_app_reports_is_reported(reader, app):
    answer = reader.read()
    assert answer.answer is Report.REPORTED
    assert answer.commit == COMMIT
    assert answer.reason == ""
    [sent] = app.sent
    assert sent.method == "GET"
    assert sent.host == HOST
    assert sent.path == PATH
    assert sent.query == ""
    assert sent.body is None
    assert sent.timeout == TIMEOUT
    assert sent.headers.get("User-Agent")
    assert not any(name.lower() == "authorization" for name in sent.headers)


def test_the_apps_other_fields_are_ignored_whatever_they_hold(reader, app):
    app.answer(
        reply_with(
            running(status="degraded", version=None, checks=[1, {"deep": "x"}], commit="short")
        )
    )
    answer = reader.read()
    assert answer.answer is Report.REPORTED
    assert answer.commit == COMMIT


def test_a_guard_that_refuses_sends_nothing_and_is_couldnt_check(outbound, app):
    # A path of the guard's shape whose dot segment resolves to another path: the permit is asked
    # about the resolved path, which isn't the reader's, so the guard refuses before sending.
    reader = RunningCommitReader(HOST, "/status/../api/health", outbound, timeout=TIMEOUT)
    answer = reader.read()
    assert answer.answer is Report.COULDNT_CHECK
    assert "permit refuses" in answer.reason
    assert app.sent == []


def test_no_answer_from_the_network_is_couldnt_check_naming_the_errors_type(reader, app):
    app.raises = TimeoutError("made-up text from the network")
    answer = reader.read()
    assert answer.answer is Report.COULDNT_CHECK
    assert "TimeoutError" in answer.reason
    assert "made-up text" not in answer.reason
    assert len(app.sent) == ATTEMPTS


@pytest.mark.parametrize(
    "host",
    ["", "App.example.test", "app.example.test:8443", "localhost", "https://app.example.test", 7],
)
def test_a_host_of_another_shape_is_refused_at_construction(outbound, host):
    with pytest.raises(ValueError):
        RunningCommitReader(host, PATH, outbound, timeout=TIMEOUT)


@pytest.mark.parametrize(
    "path", ["", "api/health", "/api/health?full=1", "/api/health#top", "/a b", None]
)
def test_a_path_of_another_shape_is_refused_at_construction(outbound, path):
    with pytest.raises(ValueError):
        RunningCommitReader(HOST, path, outbound, timeout=TIMEOUT)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True, "5"])
def test_a_timeout_of_another_shape_is_refused_at_construction(outbound, timeout):
    with pytest.raises(ValueError):
        RunningCommitReader(HOST, PATH, outbound, timeout=timeout)
