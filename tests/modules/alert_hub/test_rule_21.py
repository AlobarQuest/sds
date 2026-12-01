"""Rule 21, the alert sender's part: a send that couldn't send can be run again without harm.

The same alert gives the same request every time, so alert-hub finds the open alert by its key and
counts a repeat (its source at `35daeb4`, `src/engine/lifecycle.ts`, lines 178-188 and 197-206).
The sender itself never sends twice: the guard never tries a POST again, so the caller chooses.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.alert_hub.answers import Send


def test_rule_21_sending_the_same_alert_again_sends_the_same_request(sender, hub, made):
    first = sender.send(made.ALERT)
    hub.answer(made.accepted("repeat"))
    second = sender.send(made.ALERT)
    assert first.answer is second.answer is Send.SENT
    assert second.outcome == "repeat"
    assert len(hub.sent) == 2
    assert hub.sent[0] == hub.sent[1]


@pytest.mark.parametrize("failure", [Reply(502, b""), Reply(503, b""), TimeoutError()])
def test_rule_21_a_send_that_couldnt_send_is_never_tried_again_by_the_sender(
    sender, hub, made, waits, failure
):
    if isinstance(failure, Exception):
        hub.raises = failure
    else:
        hub.answer(failure, made.accepted())
    answer = sender.send(made.ALERT)
    assert answer.answer is Send.COULDNT_SEND
    assert len(hub.sent) == 1
    assert waits == []


def test_rule_21_the_alert_is_sent_without_a_time_or_a_counter(sender, hub, made):
    sender.send(made.ALERT)
    assert hub.sent[0].json == {
        "kind": "alert",
        "key": made.ALERT.key,
        "severity": made.ALERT.severity,
        "status": made.ALERT.status,
        "title": made.ALERT.title,
        "message": made.ALERT.message,
    }
