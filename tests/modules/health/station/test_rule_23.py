"""Rule 23, the health station's part: the station's GET goes with no credential (D-142), and
nothing the app sends reaches the reply."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from tests.modules.health.conftest import MARKER
from tests.modules.health.station.conftest import health_call


def test_rule_23_the_stations_get_goes_with_no_credential(station, outbound, app, monkeypatch):
    credentials = []
    original = outbound.send

    def watching(*args, credential, **given):
        credentials.append(credential)
        return original(*args, credential=credential, **given)

    monkeypatch.setattr(outbound, "send", watching)
    station.call(health_call())
    assert credentials == [None]
    [sent] = app.sent
    assert not any(name.lower() == "authorization" for name in sent.headers)


@pytest.mark.parametrize("status", [200, 301, 404, 500])
def test_rule_23_nothing_the_app_sends_reaches_the_reply(station, app, status):
    app.answer(Reply(status, MARKER.encode()))
    reply = station.call(health_call())
    assert MARKER not in reply.data
    assert MARKER not in repr(reply)
