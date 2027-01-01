"""Rule 23, the instance's part: a secret goes from the store to the thing that uses it. Alert-hub's
token is read at each send and kept nowhere after it, and neither secret reaches a log line."""

import pytest
from structlog.testing import capture_logs

from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from sds.instance.instance_secrets import (
    RecordPasswordUnreadError,
    TokenAtEachSend,
    client_of,
    password_into,
)
from sds.instance.runner import Runner
from sds.instance.wiring import wire
from sds.modules.alert_hub.alert import Alert
from sds.modules.bitwarden.store import BitwardenStore
from tests.instance.conftest import HOST, MADE_UP_TOKEN
from tests.instance.run.conftest import CREDENTIAL, MADE_UP_PASSWORD, changed


def held_secrets(thing, seen):
    """Every `SecretValue` reachable from `thing`'s attributes."""
    if id(thing) in seen:
        return []
    seen.add(id(thing))
    if isinstance(thing, SecretValue):
        return [thing]
    found = []
    for value in getattr(thing, "__dict__", {}).values():
        found += held_secrets(value, seen)
    return found


def sending(settings, bitwarden, hub):
    outbound = Outbound(hub, sleep=lambda seconds: None)
    return TokenAtEachSend(bitwarden.store(settings), client_of(settings), HOST, outbound, 5)


def test_rule_23_the_sender_keeps_no_token_after_a_send(settings, bitwarden, hub):
    sender = sending(settings, bitwarden, hub)
    sender.send(Alert(key="sds:a", severity="info", status="firing", title="t", message="m"))
    assert len(hub.sent) == 1
    assert held_secrets(sender, set()) == []


def test_rule_23_no_secret_reaches_a_log_line(settings, bitwarden, hub, outside, clock):
    outside.npm.raises = OSError(MADE_UP_PASSWORD)
    sender = sending(settings, bitwarden, hub)
    with capture_logs() as logs:
        Runner(
            wire(settings, changed(outside, sender=sender), clock=clock, credential=CREDENTIAL),
            clock,
        ).one_pass()
    assert hub.sent != []
    assert MADE_UP_TOKEN not in str(logs)
    assert MADE_UP_PASSWORD not in str(logs)


def test_rule_23_a_store_that_fails_with_the_records_password_shows_none_of_it(
    settings, bitwarden, monkeypatch
):
    store = bitwarden.store(settings)

    def fails(self, name):
        raise OSError(MADE_UP_PASSWORD)

    monkeypatch.setattr(BitwardenStore, "look_up", fails)
    parameters = {}
    with pytest.raises(RecordPasswordUnreadError) as unread:
        password_into(store, client_of(settings), parameters)
    assert MADE_UP_PASSWORD not in str(unread.value)
    assert parameters == {}
