"""Rule 23, the restart's and the logs' part: the landlord credential goes only into the
Authorization header and never into a reason or a `repr`; and an app's logs, which may hold a
secret, go only to the part that asked: their text reaches no log line and no `repr`, and can't be
pickled, copied, or written as JSON, so it can't reach the record."""

import copy
import json
import logging
import pickle
from dataclasses import asdict

import pytest

from sds.identity_and_secrets.outbound import NoAnswer
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.restart_logs.conftest import APP, ASK_ID

MARKER = "zz-made-up-secret-in-the-logs"


def test_rule_23_the_credential_is_scrubbed_from_a_reason(restarts, logs, landlord, asker):
    landlord.raises = NoAnswer(f"the landlord echoed {CREDENTIAL}")
    for answer in (restarts.restart(APP, ASK_ID), logs.read_logs(APP, 2)):
        assert CREDENTIAL not in answer.reason
        assert CREDENTIAL not in repr(answer)
    assert CREDENTIAL not in repr(restarts) + repr(logs) + repr(asker)


def test_rule_23_the_credential_is_only_in_the_authorization_header(restarts, logs, landlord):
    landlord.answer(
        reply(202, {"resource": APP, "ask_id": ASK_ID}), reply(200, {"resource": APP, "logs": ""})
    )
    restarts.restart(APP, ASK_ID)
    logs.read_logs(APP, 2)
    for sent in landlord.sent:
        assert CREDENTIAL.encode() not in sent.body
        assert [k for k, v in sent.headers.items() if CREDENTIAL in v] == ["Authorization"]


def test_rule_23_the_logs_text_reaches_no_log_line(logs, landlord, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    landlord.answer(reply(200, {"resource": APP, "logs": MARKER}))
    answer = logs.read_logs(APP, 2)
    assert answer.logs.reveal() == MARKER
    captured = capsys.readouterr()
    assert MARKER not in caplog.text + captured.out + captured.err


def test_rule_23_the_logs_text_is_in_no_repr_and_cant_be_copied_or_written(logs, landlord):
    landlord.answer(reply(200, {"resource": APP, "logs": MARKER}))
    answer = logs.read_logs(APP, 2)
    shown = (repr(answer), str(answer), f"{answer}", repr(answer.logs), f"{answer.logs}")
    assert all(MARKER not in each for each in shown)
    for copied in (pickle.dumps, copy.copy, copy.deepcopy, json.dumps):
        with pytest.raises(TypeError):
            copied(answer.logs)
    for copied in (pickle.dumps, asdict):
        with pytest.raises(TypeError):
            copied(answer)
