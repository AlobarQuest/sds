"""Rule 23: the heartbeat's address never appears in a log line, an error, or the health answer,
whether it's sent, fails, is redirected, or can't be used."""

import json

import pytest

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import Reply
from tests.landlord.conftest import log_lines
from tests.landlord.health.conftest import health_of, place_address


@pytest.mark.parametrize("outcome", ["taken", "fails", "redirected", "echoed", "not an address"])
def test_rule_23_the_heartbeats_address_is_never_said(heartbeat, landlord, address, capfd, outcome):
    secret = address.rsplit("/", 1)[1]
    replies = {
        "taken": [Reply(200, b"OK")],
        "fails": [ValueError(address)],
        "redirected": [Reply(302, b"", address)],
        "echoed": [Reply(404, address.encode())],
        "not an address": [],
    }[outcome]
    placed = f"{address}?{secret}" if outcome == "not an address" else address
    beating, sender = heartbeat(*replies, placed=placed)
    beating.beat(Result("made up", Answer.PASSED))
    place_address(landlord.paths["heartbeat"], placed)
    health = json.dumps(health_of(landlord)[1])
    captured = capfd.readouterr()
    assert len(sender.sent) == len(replies)
    assert log_lines(captured)
    assert secret not in captured.out + captured.err + health + repr(beating)
    assert "healthchecks.example.test" not in captured.out + captured.err + health
