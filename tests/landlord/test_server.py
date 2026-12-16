"""The server: its health and running-commit paths, what it answers outside the three asks, its
cap on a body, and one JSON log line for each request."""

import json

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.server import LARGEST_BODY
from sds.modules.running_commit.replies import COMMIT_FIELD
from tests.landlord.conftest import BUILT_FROM, log_lines


def test_health_is_200(landlord):
    status, body = landlord.ask("/health", None, method="GET", credential="")
    assert (status, json.loads(body)) == (200, {"status": "live"})


def test_the_running_commit_is_the_one_it_was_built_from(landlord):
    status, body = landlord.ask("/version", None, method="GET", credential="")
    assert (status, json.loads(body)) == (200, {COMMIT_FIELD: BUILT_FROM})


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/no-such-path", 404),
        ("POST", "/no-such-path", 404),
        ("GET", GITHUB_TOKEN_PATH, 405),
        ("POST", "/health", 405),
        ("PUT", GITHUB_TOKEN_PATH, 405),
        ("POST", GITHUB_TOKEN_PATH + "/", 404),
        ("POST", GITHUB_TOKEN_PATH + "?resource=a-web", 404),
    ],
)
def test_what_isnt_an_ask_or_a_path_it_serves_has_no_body(landlord, method, path, status):
    assert landlord.ask(path, b"{}", method=method) == (status, b"")


def test_a_body_past_the_cap_is_413_and_isnt_read(landlord):
    status, body = landlord.ask(GITHUB_TOKEN_PATH, b"{" + b" " * LARGEST_BODY + b"}")
    assert (status, body) == (413, b"")
    assert landlord.tokens.asked == []


@pytest.mark.parametrize(
    "headers",
    [
        b"",
        b"Content-Length: nine\r\n",
        b"Content-Length: -1\r\n",
        b"Transfer-Encoding: chunked\r\nContent-Length: 2\r\n",
    ],
)
def test_a_body_whose_length_isnt_given_plainly_is_400(landlord, headers):
    credential = landlord.credentials["client-a"].encode()
    request = (
        b"POST " + GITHUB_TOKEN_PATH.encode() + b" HTTP/1.1\r\nHost: landlord\r\n"
        b"Authorization: Bearer " + credential + b"\r\n" + headers + b"\r\n{}"
    )
    assert landlord.raw(request).startswith(b"HTTP/1.0 400 ")
    assert landlord.tokens.asked == []


def test_each_request_writes_one_json_log_line_naming_who_asked_and_the_answer(landlord, capfd):
    landlord.ask(GITHUB_TOKEN_PATH, {"resource": "b-web"})
    [line] = log_lines(capfd.readouterr())
    assert line["path"] == GITHUB_TOKEN_PATH
    assert line["status"] == 403
    assert line["client"] == "client-a"
    assert line["resource"] == "b-web"


def test_a_vendor_failure_is_logged_with_its_reason(landlord, capfd):
    landlord.tokens.failing = True
    landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    [line] = log_lines(capfd.readouterr())
    assert (line["status"], line["reason"]) == (503, "GitHub gave no token")


def test_an_error_nothing_else_answers_is_500_logs_its_type_and_the_server_goes_on(landlord, capfd):
    def broken(repository):
        raise RuntimeError("made-up failure text")

    landlord.tokens.token_for = broken
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"}) == (500, b"")
    [line] = log_lines(capfd.readouterr())
    assert (line["status"], line["error"]) == (500, "RuntimeError")
    assert "made-up failure text" not in json.dumps(line)
    assert landlord.ask("/health", None, method="GET", credential="")[0] == 200


@pytest.mark.parametrize("method", ["HEAD", "OPTIONS", "TRACE"])
def test_another_method_has_no_body_and_is_logged(landlord, capfd, method):
    status, body = landlord.ask("/health", None, method=method, credential="")
    assert status in (404, 405, 501)
    assert body == b""
    assert [line["status"] for line in log_lines(capfd.readouterr())] == [status]


def test_a_request_it_cant_read_has_no_body_and_is_logged(landlord, capfd):
    reply = landlord.raw(b"NOT A REQUEST LINE AT ALL\r\n\r\n")
    head, _, body = reply.partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.0 400 ")
    assert body == b""
    assert [line["status"] for line in log_lines(capfd.readouterr())] == [400]


def test_a_length_of_more_digits_than_the_cap_has_is_413(landlord):
    credential = landlord.credentials["client-a"].encode()
    request = (
        b"POST " + GITHUB_TOKEN_PATH.encode() + b" HTTP/1.1\r\nHost: landlord\r\n"
        b"Authorization: Bearer " + credential + b"\r\nContent-Length: " + b"9" * 5000 + b"\r\n\r\n"
    )
    assert landlord.raw(request).startswith(b"HTTP/1.0 413 ")
