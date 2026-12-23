"""Rule 23, for a put-back through the real wiring: the value goes from the store to the landlord's
place ask alone. No log line, alert, or address holds it, or its fingerprint."""

import json

import pytest

from sds.instance.json_logs import configure_logging
from sds.instance.runner_alerts import RunnerAlert
from tests.identity_and_secrets.landlord.conftest import reply
from tests.instance.run.alerts.conftest import titled
from tests.instance.run.credential.conftest import CURRENT


@pytest.mark.parametrize("answers", ["placed", "echoes the value", "raises with the value"])
def test_rule_23_the_value_is_in_the_place_ask_and_nowhere_else(
    joined, run, landlord, hub, capfd, answers
):
    configure_logging("instance-a")
    if answers == "echoes the value":
        landlord.answer(reply(500, {"error": CURRENT.reveal()}))
    elif answers == "raises with the value":
        landlord.raises = OSError(CURRENT.reveal())

    run(joined())()

    [asked] = [each for each in landlord.sent if CURRENT.reveal() in repr(each)]
    assert json.loads(asked.body)["value"] == CURRENT.reveal()
    assert CURRENT.reveal() not in asked.url + repr(asked.headers)
    captured = capfd.readouterr()
    assert "the landlord was asked to place" in captured.out
    raised = titled(hub, RunnerAlert.CREDENTIAL_NOT_KNOWN_TO_WORK.title)
    assert bool(raised) is (answers != "placed")
    for said in (captured.out, captured.err, repr(hub.sent)):
        assert CURRENT.reveal() not in said
        assert CURRENT.fingerprint.sha256 not in said
