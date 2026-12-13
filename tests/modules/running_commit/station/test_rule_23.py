"""Rule 23, the running-commit station's part: the station's GET goes with no credential (D-142),
and nothing the app sends but a commit reaches the reply."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from tests.modules.running_commit.conftest import MARKER, reply_with, running
from tests.modules.running_commit.station.conftest import running_commit_call


def test_rule_23_the_stations_get_goes_with_no_credential(station, outbound, app, monkeypatch):
    credentials = []
    original = outbound.send

    def watching(*args, credential, **given):
        credentials.append(credential)
        return original(*args, credential=credential, **given)

    monkeypatch.setattr(outbound, "send", watching)
    station.call(running_commit_call())
    assert credentials == [None]
    [sent] = app.sent
    assert not any(name.lower() == "authorization" for name in sent.headers)


@pytest.mark.parametrize(
    "app_reply",
    [reply_with(running(note=MARKER)), Reply(200, MARKER.encode()), Reply(500, MARKER.encode())],
    ids=["beside a commit", "as the body", "on a 500"],
)
def test_rule_23_nothing_the_app_sends_but_a_commit_reaches_the_reply(station, app, app_reply):
    app.answer(app_reply)
    reply = station.call(running_commit_call())
    assert MARKER not in reply.data
    assert MARKER not in repr(reply)
