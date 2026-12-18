"""Rule 30, the HTTPS redirect reader's part: the app's reply is checked before it's used. Only a
redirect status whose `Location` is the same host over HTTPS, on HTTPS's own port, passes; and no
failed reason repeats what the app wrote."""

import pytest

from sds.checks.result import Answer
from tests.modules.https_redirect.conftest import HOST, MARKER, FakeConnection, FakeReply, read


@pytest.mark.parametrize(
    "reply",
    [
        FakeReply(200, None),
        FakeReply(301, None),
        FakeReply(301, f"http://{HOST}/"),
        FakeReply(301, f"https://other.example.test/{MARKER}"),
        FakeReply(301, f"https://{HOST}.{MARKER}.test/"),
        FakeReply(301, f"https://{HOST}:8443/"),
        FakeReply(301, f"//{HOST}/"),
        FakeReply(301, f"https://other.example.test\\@{HOST}/"),
        FakeReply(301, f"https://{MARKER}@{HOST}/"),
        FakeReply(300, f"https://{HOST}/"),
        FakeReply(404, f"https://{HOST}/"),
    ],
)
def test_rule_30_anything_but_a_redirect_to_the_same_host_over_https_fails(reply):
    found = read(FakeConnection(reply))
    assert found.answer is Answer.FAILED
    assert MARKER not in found.reason
