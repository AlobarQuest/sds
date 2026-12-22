"""Rule 21, the HTTPS redirect reader's part: one limit covers the whole read, so a host that never
answers, or answers a byte at a time, is couldn't check at the limit."""

import http.client
import time

import pytest

from sds.checks.result import Answer
from sds.modules.https_redirect.reader import read_redirect
from tests.fakes.slow_server.conftest import ADDRESS, Beating, SlowServer
from tests.modules.https_redirect.conftest import HOST

LIMIT = 1.0
SOON = 5.0


@pytest.mark.parametrize(
    ("first", "byte"),
    [(b"", b""), (b"HTTP/1.1 301 Moved\r\nLocation: ", b"a")],
    ids=["never answers", "headers a byte at a time"],
)
def test_rule_21_a_slow_host_is_couldnt_check_at_the_limit_and_nothing_else_waits(first, byte):
    with SlowServer(first, byte) as server, Beating() as beating:

        def connect(host, port, *, timeout):
            return http.client.HTTPConnection(ADDRESS, server.port, timeout=timeout)

        start = time.monotonic()
        found = read_redirect(HOST, timeout=LIMIT, connect=connect)
        assert LIMIT <= time.monotonic() - start < SOON
        assert server.left.wait(SOON)
    assert found.answer is Answer.COULDNT_CHECK
    assert "TimeoutError" in found.reason
    assert beating.longest < LIMIT
