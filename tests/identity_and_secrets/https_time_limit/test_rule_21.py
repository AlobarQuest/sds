"""Rule 21, the HTTPS sender's part: one limit covers the whole request, headers and body, so a
server that never answers, or answers a byte at a time, never holds what asked it."""

import socket
import time

import pytest

from sds.identity_and_secrets.outbound import Reply
from tests.fakes.slow_server.conftest import Beating, SlowServer

LIMIT = 1.0
# Past the limit, for a busy machine, and far below what the slow servers take.
SOON = 5.0
OK = b"HTTP/1.1 200 OK\r\n"

SLOW = {
    "never answers": (b"", b""),
    "headers a byte at a time": (OK + b"X-Slow: ", b"a"),
    "body a byte at a time": (OK + b"Content-Length: 1000000\r\n\r\n", b"a"),
    "body with no length, a byte at a time": (OK + b"\r\n", b"a"),
    "an error's body a byte at a time": (b"HTTP/1.1 500 No\r\nContent-Length: 99999\r\n\r\n", b"a"),
}


@pytest.mark.parametrize(("first", "byte"), SLOW.values(), ids=SLOW.keys())
def test_rule_21_a_slow_server_is_no_answer_at_the_limit_and_nothing_else_waits(
    slow, get, first, byte
):
    with slow(first, byte) as server, Beating() as beating:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            get(server, LIMIT)
        assert LIMIT <= time.monotonic() - start < SOON
        # The connection is closed too, so nothing goes on reading what the server sends.
        assert server.left.wait(SOON)
    assert beating.longest < LIMIT


def test_rule_21_a_server_that_never_starts_https_is_no_answer_at_the_limit(get):
    with SlowServer() as server:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            get(server, LIMIT)
        assert time.monotonic() - start < SOON


def test_rule_21_a_host_whose_name_is_never_answered_is_no_answer_at_the_limit(get, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_, **__: time.sleep(SOON))
    with SlowServer() as server:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            get(server, LIMIT)
        assert time.monotonic() - start < SOON


def test_rule_21_an_answer_within_the_limit_is_whole(slow, get):
    with slow(OK + b"Content-Length: 4\r\n\r\n", b"a") as server:
        assert get(server, 30.0) == Reply(200, b"aaaa")


def test_rule_21_a_health_check_needs_no_body_so_a_slow_one_holds_nothing(slow, get):
    with slow(OK + b"Content-Length: 1000000\r\n\r\n", b"a") as server:
        assert get(server, 30.0, 0) == Reply(200, b"")
        assert server.left.wait(SOON)
