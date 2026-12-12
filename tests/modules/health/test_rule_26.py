"""Rule 26, the health read's part: the reader's permit allows only a GET on its own host and
path.

The reader's GETs go with the guard's GET permit for its address; the guard asks that permit
before anything is sent, so a POST, another path, and another host are each refused with nothing
sent.
"""

import pytest

from sds.identity_and_secrets.outbound import Refused, get_permit_for
from sds.modules.health.reader import HEADERS, HealthReader
from tests.modules.health.conftest import HOST, PATH, TIMEOUT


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


def test_rule_26_the_readers_permit_is_asked_about_its_own_get_alone(outbound, app, monkeypatch):
    asked = []
    original = outbound.send

    def watching(*args, permit, **given):
        asked.append(permit)
        return original(*args, permit=permit, **given)

    monkeypatch.setattr(outbound, "send", watching)
    HealthReader(HOST, PATH, outbound, timeout=TIMEOUT).read()
    [permit] = asked
    assert permit("GET", HOST, PATH) is True
    assert permit("POST", HOST, PATH) is False
    assert permit("GET", HOST, "/api/admin") is False
    assert permit("GET", "other.example.test", PATH) is False
