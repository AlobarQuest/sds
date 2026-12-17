"""Rule 30, the restart's and the logs' part: the landlord's reply is checked whole before it's
used. Anything not of the contract is couldn't check, and the landlord's text never reaches a
reason."""

import pytest

from sds.identity_and_secrets.landlord_logs import MOST_LOG_BYTES, Logs
from sds.identity_and_secrets.landlord_restart import Restart
from sds.identity_and_secrets.outbound import NoAnswer
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.restart_logs.conftest import APP, ASK_ID

MARKER = "zz-restart-logs-marker"


@pytest.mark.parametrize(
    "status, body",
    [
        (202, {"resource": "another-app", "ask_id": ASK_ID}),
        (202, {"resource": APP, "ask_id": "another-ask"}),
        (202, {"resource": APP, "ask_id": ASK_ID, "extra": MARKER}),
        (202, {"resource": APP}),
        (202, [MARKER]),
        (202, b"not json " + MARKER.encode()),
        (200, {"resource": APP, "ask_id": ASK_ID}),
        (403, {"refused": MARKER}),
        (403, {"refused": "over_share"}),
        (403, {"refused": "not_a_name"}),
        (500, {"error": MARKER}),
    ],
)
def test_rule_30_a_restart_reply_not_of_the_contract_is_couldnt_check(
    restarts, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = restarts.restart(APP, ASK_ID)
    assert answer.answer is Restart.COULDNT_CHECK
    assert (answer.resource, answer.refusal) == (None, None)
    assert MARKER not in answer.reason


@pytest.mark.parametrize(
    "status, body",
    [
        (200, {"resource": "another-app", "logs": "one"}),
        (200, {"resource": APP, "logs": "one", "extra": MARKER}),
        (200, {"resource": APP, "logs": ["one", MARKER]}),
        (200, {"resource": APP, "logs": None}),
        (200, {"resource": APP}),
        (200, {"resource": APP, "logs": "one\ntwo\nthree " + MARKER}),
        (200, {"resource": APP, "logs": "x" * (MOST_LOG_BYTES + 1)}),
        (200, b'{"resource": "client-a-app", "logs": "\\ud800"}'),
        (200, b"not json " + MARKER.encode()),
        (202, {"resource": APP, "logs": MARKER}),
        (403, {"refused": MARKER}),
        (500, {"error": MARKER}),
    ],
)
def test_rule_30_a_logs_reply_not_of_the_contract_is_couldnt_check(logs, landlord, status, body):
    landlord.answer(reply(status, body))
    answer = logs.read_logs(APP, 2)
    assert answer.answer is Logs.COULDNT_CHECK
    assert (answer.resource, answer.logs, answer.refusal) == (None, None, None)
    assert MARKER not in answer.reason


def test_rule_30_no_answer_is_couldnt_check(restarts, logs, landlord):
    landlord.raises = NoAnswer("the landlord timed out")
    assert restarts.restart(APP, ASK_ID).answer is Restart.COULDNT_CHECK
    assert logs.read_logs(APP, 2).answer is Logs.COULDNT_CHECK
