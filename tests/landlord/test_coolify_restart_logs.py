"""The Coolify adapter's restart and logs: a restart asks Coolify to restart the one application,
and logs are read from the one application's or database's container, each reply checked before
it's used (rule 30). Its sender is a fake, so nothing reaches Coolify."""

import pytest

from sds.landlord.coolify import Coolify
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound

HOST = "coolify.example.test"
TOKEN = "made-up-coolify-token"
QUEUED = json_reply(200, {"message": "Restart request queued.", "deployment_uuid": "madeup1"})
MARKER = "zz-coolify-marker"


def coolify(sender, token: str | None = TOKEN):
    return Coolify(HOST, Placed(token), outbound(sender))


def test_a_restart_asks_coolify_to_restart_the_one_application():
    sender = FakeSender(QUEUED)
    coolify(sender).restart("appuuida1")
    [sent] = sender.sent
    assert (sent.method, sent.url) == (
        "POST",
        f"https://{HOST}/api/v1/applications/appuuida1/restart",
    )
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize(
    "kind, path",
    [("app_logs", "applications/appuuida1"), ("database_logs", "databases/appuuida1")],
)
def test_logs_are_read_from_the_one_resource_with_the_lines_asked(kind, path):
    sender = FakeSender(json_reply(200, {"logs": "one\ntwo\n"}))
    assert getattr(coolify(sender), kind)("appuuida1", 2) == "one\ntwo\n"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("GET", f"https://{HOST}/api/v1/{path}/logs?lines=2")


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(200, {"message": "queued"}),
        json_reply(200, {"deployment_uuid": " "}),
        json_reply(200, {"deployment_uuid": 7}),
        json_reply(200, [MARKER]),
        json_reply(201, {"deployment_uuid": "madeup1"}),
        json_reply(429, {"message": MARKER}),
    ],
)
def test_rule_30_a_restart_coolify_didnt_queue_fails(reply):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(reply)).restart("appuuida1")
    assert MARKER not in str(failed.value)


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(200, {"logs": ["one", MARKER]}),
        json_reply(200, {"lines": MARKER}),
        json_reply(200, MARKER),
        json_reply(404, {"message": MARKER}),
    ],
)
def test_rule_30_logs_not_given_as_text_fail(reply):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(reply)).app_logs("appuuida1", 2)
    assert MARKER not in str(failed.value)


def test_a_token_not_placed_restarts_nothing_and_reads_nothing():
    sender = FakeSender()
    with pytest.raises(VendorFailed):
        coolify(sender, token=None).restart("appuuida1")
    with pytest.raises(VendorFailed):
        coolify(sender, token=None).database_logs("appuuida1", 2)
    assert sender.sent == []


def test_a_databases_engine_is_read_from_the_one_database():
    sender = FakeSender(
        json_reply(200, {"uuid": "dbuuida1", "database_type": "standalone-postgresql"})
    )
    assert coolify(sender).database_engine("dbuuida1") == "standalone-postgresql"
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("GET", f"https://{HOST}/api/v1/databases/dbuuida1")
