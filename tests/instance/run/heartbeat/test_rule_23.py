"""Rule 23: the heartbeat's address never appears in a log line, an error, or the health answer."""

import json

import pytest
from fastapi.testclient import TestClient

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import Reply
from sds.instance.json_logs import configure_logging
from sds.instance.serving import instance_application


@pytest.mark.parametrize("outcome", ["taken", "fails", "redirected", "echoed", "not an address"])
def test_rule_23_the_heartbeats_address_is_never_said(
    settings, outside, wired, clock, heartbeat, healthchecks, address, placed, capfd, outcome
):
    configure_logging("made-up-instance")
    secret = address.rsplit("/", 1)[1]
    healthchecks.replies = {
        "fails": [ValueError(address)],
        "redirected": [Reply(302, b"", address)],
        "echoed": [Reply(404, address.encode())],
    }.get(outcome, [])
    if outcome == "not an address":
        placed.chmod(0o600)
        placed.write_text(f"{address}?{secret}")
        placed.chmod(0o400)

    heartbeat.beat(Result("made up", Answer.FAILED, "a made-up reason"))
    application = instance_application(settings, wired, outside, heartbeat, "1" * 40, clock=clock)
    answer = TestClient(application).get("/health/ready").text

    said = "".join(capfd.readouterr()) + answer + repr(heartbeat)
    assert "a made-up reason" in said or outcome == "not an address"
    assert json.loads(answer)["heartbeat"] == (
        "couldn't check" if outcome == "not an address" else "set up"
    )
    assert secret not in said
    assert "healthchecks.example.test" not in said
