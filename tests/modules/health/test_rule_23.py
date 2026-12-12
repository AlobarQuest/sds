"""Rule 23, the health read's part: the read holds no secret and sends none, and nothing the app
sends reaches a reason or a `repr`.

The app holds no SDS secret, so every GET goes with no credential and no Authorization header, and
the reply's body is never read.
"""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.call import COULDNT_READ, FAILED_READ, read_reply
from sds.modules.health.call import reply as call_reply_of
from tests.modules.health.conftest import HOST, PATH, malformed_replies

APPS_TEXT = "made-up-text-the-app-sent"


def test_rule_23_no_request_holds_an_authorization_header(reader, app):
    app.answer(Reply(503, b""), Reply(503, b""), Reply(200, b""))
    reader.read()
    reader.read()
    assert len(app.sent) == 4
    for sent in app.sent:
        assert not any(name.lower() == "authorization" for name in sent.headers)


@pytest.mark.parametrize("status", [200, 301, 404, 500, 503])
def test_rule_23_nothing_the_app_sends_reaches_a_reason_or_a_repr(reader, app, status):
    app.answer(Reply(status, APPS_TEXT.encode()))
    answer = reader.read()
    assert APPS_TEXT not in answer.reason
    assert APPS_TEXT not in repr(answer)
    assert APPS_TEXT not in repr(reader)


def test_rule_23_the_networks_text_never_reaches_a_reason(reader, app):
    app.raises = ConnectionResetError(APPS_TEXT)
    answer = reader.read()
    assert answer.answer is Answer.COULDNT_CHECK
    assert APPS_TEXT not in answer.reason


def test_rule_23_the_readers_repr_names_only_its_host_and_path(reader):
    assert repr(reader) == f"HealthReader({HOST}{PATH})"


ECHOED = malformed_replies(APPS_TEXT)


@pytest.mark.parametrize("text", ECHOED.values(), ids=ECHOED.keys())
def test_rule_23_no_call_replys_text_reaches_the_reason_its_read_gives(text):
    answer = read_reply(text, HOST, PATH)
    assert answer.answer is Answer.COULDNT_CHECK
    assert APPS_TEXT not in answer.reason
    assert APPS_TEXT not in repr(answer)


@pytest.mark.parametrize(
    ("answer", "fixed"), [(Answer.FAILED, FAILED_READ), (Answer.COULDNT_CHECK, COULDNT_READ)]
)
def test_rule_23_a_call_reply_never_holds_the_readers_reason(answer, fixed):
    said = HealthAnswer(answer, reason=f"the app said {APPS_TEXT}")
    text = call_reply_of(HOST, PATH, said)
    assert APPS_TEXT not in text
    assert read_reply(text, HOST, PATH).reason == fixed
