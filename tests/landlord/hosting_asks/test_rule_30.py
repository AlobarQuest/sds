"""Rule 30, the restart's and the logs' part: each ask's body is checked against its contract
before it's used, and one of another shape is `400`, with the hosting asked nothing. Coolify's
replies are checked in `test_coolify_restart_logs`."""

import pytest

from sds.identity_and_secrets.landlord_logs import LOGS_PATH, MOST_LINES
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from tests.landlord.hosting_asks.conftest import logs_body, restart_body


@pytest.mark.parametrize(
    "body",
    [
        restart_body(ask_id="Not A Name"),
        restart_body(ask_id=7),
        restart_body(resource="Not A Name"),
        restart_body(extra="made-up"),
        {"resource": "a-web-app"},
        [restart_body()],
        b"not json",
    ],
)
def test_rule_30_a_restart_not_of_the_contract_is_malformed(hosted, body):
    assert hosted.ask(RESTART_PATH, body) == (400, b"")
    assert hosted.hosting.restarted == []


@pytest.mark.parametrize(
    "body",
    [
        logs_body(lines=0),
        logs_body(lines=-1),
        logs_body(lines=MOST_LINES + 1),
        logs_body(lines="2"),
        logs_body(lines=2.0),
        logs_body(lines=True),
        logs_body(resource="Not A Name"),
        logs_body(extra="made-up"),
        {"resource": "a-web-app"},
        b"not json",
    ],
)
def test_rule_30_logs_not_of_the_contract_are_malformed(hosted, body):
    assert hosted.ask(LOGS_PATH, body) == (400, b"")
    assert hosted.hosting.logs_read == []
