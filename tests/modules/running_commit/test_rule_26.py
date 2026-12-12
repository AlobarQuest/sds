"""Rule 26, the running-commit read's part: the reader's permit allows only a GET on its own host
and path.

The guard asks the permit before anything is sent, so a POST, another path, and another host are
each refused with nothing sent.
"""

import pytest

from sds.identity_and_secrets.outbound import Refused, get_permit_for
from sds.modules.running_commit.reader import HEADERS
from tests.modules.running_commit.conftest import HOST, PATH, TIMEOUT


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("POST", HOST, PATH),
        ("PUT", HOST, PATH),
        ("DELETE", HOST, PATH),
        ("GET", HOST, "/api/admin"),
        ("GET", HOST, PATH + "/"),
        ("GET", "other.example.test", PATH),
        ("GET", "app.example.test.other.test", PATH),
    ],
)
def test_rule_26_the_permit_refuses_all_but_a_get_on_its_host_and_path(
    outbound, app, method, host, path
):
    with pytest.raises(Refused):
        outbound.send(
            method,
            host,
            path,
            query=(),
            headers=HEADERS,
            permit=get_permit_for(HOST, PATH),
            credential=None,
            body=None,
            timeout=TIMEOUT,
        )
    assert app.sent == []


def test_rule_26_the_permit_allows_a_get_on_its_host_and_path():
    assert get_permit_for(HOST, PATH)("GET", HOST, PATH) is True
