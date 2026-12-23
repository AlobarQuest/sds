"""Rule 21, the plain HTTP part of the real sender: a private host's reply has the same one limit on
the whole request and the same caps on its body as a public one's."""

import time

import pytest

from sds.identity_and_secrets.https_sender import BodyTooLarge, https_sender
from sds.identity_and_secrets.outbound import Reply
from tests.fakes.slow_server.conftest import ADDRESS, SlowServer

LIMIT = 1.0
SOON = 5.0
OK = b"HTTP/1.1 200 OK\r\n"


def get(server, timeout, *largest_body):
    url = f"http://{ADDRESS}:{server.port}/works"
    return https_sender()("GET", url, {"User-Agent": "t"}, None, timeout, *largest_body)


@pytest.mark.parametrize(
    ("first", "byte"),
    [
        (b"", b""),
        (OK + b"X-Slow: ", b"a"),
        (OK + b"Content-Length: 1000000\r\n\r\n", b"a"),
    ],
    ids=["never answers", "headers a byte at a time", "body a byte at a time"],
)
def test_rule_21_a_slow_private_host_is_no_answer_at_the_limit_and_is_let_go(first, byte):
    with SlowServer(first, byte) as server:
        start = time.monotonic()
        with pytest.raises(TimeoutError):
            get(server, LIMIT)
        assert LIMIT <= time.monotonic() - start < SOON
        assert server.left.wait(SOON)


def test_rule_21_a_private_hosts_body_past_the_cap_is_refused():
    with SlowServer(OK + b"Content-Length: 11\r\n\r\n" + b"a" * 11) as server:
        with pytest.raises(BodyTooLarge):
            get(server, 30.0, 10)


def test_rule_21_a_private_hosts_answer_within_the_limit_is_whole():
    with SlowServer(OK + b"Content-Length: 4\r\n\r\naaaa") as server:
        assert get(server, 30.0) == Reply(200, b"aaaa")
