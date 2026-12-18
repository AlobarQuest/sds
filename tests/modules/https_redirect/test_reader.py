"""The HTTPS redirect reader: one plain-HTTP GET to a member's app's public host, passed only when
it answers a redirect to the same host over HTTPS. Its connection is a fake, so nothing is sent."""

import pytest

from sds.checks.result import Answer
from sds.modules.https_redirect.reader import read_redirect
from tests.modules.https_redirect.conftest import HOST, MARKER, FakeConnection, FakeReply, read


@pytest.mark.parametrize("status", [301, 302, 307, 308])
@pytest.mark.parametrize(
    "location", [f"https://{HOST}/", f"https://{HOST}", f"https://{HOST}:443/"]
)
def test_a_redirect_to_the_same_host_over_https_passes(status, location):
    connection = FakeConnection(FakeReply(status, location))
    assert read(connection).answer is Answer.PASSED
    assert connection.made == [(HOST, 80, 5.0)]
    [(method, path, headers)] = connection.sent
    assert (method, path) == ("GET", "/")
    assert "Authorization" not in headers
    assert connection.closed


def test_a_read_that_cant_be_made_is_couldnt_check_naming_the_errors_type_alone():
    found = read(FakeConnection(failure=TimeoutError(MARKER)))
    assert found.answer is Answer.COULDNT_CHECK
    assert "TimeoutError" in found.reason
    assert MARKER not in found.reason


def test_a_host_not_of_the_guards_shape_is_refused_before_anything_is_sent():
    connection = FakeConnection(FakeReply(301, f"https://{HOST}/"))
    with pytest.raises(ValueError):
        read_redirect("http://app.example.test", timeout=5.0, connect=connection)
    assert connection.made == []
