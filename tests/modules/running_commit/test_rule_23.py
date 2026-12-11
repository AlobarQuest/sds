"""Rule 23, the running-commit read's part: the read holds no secret and sends none, and nothing
the app sends reaches a reason or a `repr`.

The app holds no SDS secret (D-142), so every GET goes with no credential and no Authorization
header.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.modules.running_commit.call import COULDNT_READ, read_reply
from sds.modules.running_commit.call import reply as call_reply_of
from tests.modules.running_commit.conftest import (
    COMMIT,
    HOST,
    PATH,
    malformed_replies,
    reply_with,
    running,
)

APPS_TEXT = "made-up-text-the-app-sent"


def test_rule_23_no_request_holds_an_authorization_header(reader, app):
    app.answer(Reply(503, b""), Reply(503, b""), reply_with(running()))
    reader.read()
    reader.read()
    assert len(app.sent) == 4
    for sent in app.sent:
        assert not any(name.lower() == "authorization" for name in sent.headers)


@pytest.mark.parametrize(
    "reply",
    [
        Reply(200, APPS_TEXT.encode()),
        Reply(200, json.dumps({APPS_TEXT: COMMIT}).encode()),
        reply_with(running(APPS_TEXT)),
        reply_with(running(COMMIT.upper() + APPS_TEXT)),
        reply_with(running(error=APPS_TEXT), status=500),
        Reply(404, APPS_TEXT.encode()),
    ],
)
def test_rule_23_nothing_the_app_sends_reaches_a_reason_or_a_repr(reader, app, reply):
    app.answer(reply)
    answer = reader.read()
    assert answer.answer is Report.COULDNT_CHECK
    assert APPS_TEXT not in answer.reason
    assert APPS_TEXT not in repr(answer)
    assert APPS_TEXT not in repr(reader)


def test_rule_23_the_readers_repr_names_only_its_host_and_path(reader):
    assert repr(reader) == f"RunningCommitReader({HOST}{PATH})"


ECHOED = malformed_replies(APPS_TEXT)


@pytest.mark.parametrize("text", ECHOED.values(), ids=ECHOED.keys())
def test_rule_23_no_call_replys_text_reaches_the_reason_its_read_gives(text):
    answer = read_reply(text, HOST, PATH)
    assert answer.answer is Report.COULDNT_CHECK
    assert APPS_TEXT not in answer.reason
    assert APPS_TEXT not in repr(answer)


def test_rule_23_a_call_reply_never_holds_the_readers_reason():
    said = RunningCommitAnswer(Report.COULDNT_CHECK, reason=f"the app said {APPS_TEXT}")
    text = call_reply_of(HOST, PATH, said)
    assert APPS_TEXT not in text
    assert read_reply(text, HOST, PATH).reason == COULDNT_READ
