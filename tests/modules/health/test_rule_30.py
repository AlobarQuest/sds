"""Rule 30, the health read's part: what arrives from outside is checked before it's used.

The app's reply is judged by its status alone, and its body is never read, so a body that would
fail any parse can't change the answer. A call's reply is read strictly: anything but the shape
the call writes, about the host and path asked, is couldn't check and never raises.
"""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.https_sender import BodyTooLarge
from sds.identity_and_secrets.outbound import Reply
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.call import NOT_ASKED, NOT_ITS_KEYS, REASONS, read_reply
from tests.modules.health.conftest import (
    HOST,
    MARKER,
    PATH,
    UNPARSEABLE,
    call_reply,
    malformed_replies,
)


def test_rule_30_a_200_with_a_body_that_fails_any_parse_is_passed(reader, app):
    app.answer(Reply(200, UNPARSEABLE))
    assert reader.read() == HealthAnswer(Answer.PASSED)


def test_rule_30_a_body_that_would_nest_past_reading_is_never_read(reader, app):
    app.answer(Reply(200, b"[" * 100_000))
    assert reader.read().answer is Answer.PASSED


@pytest.mark.parametrize("status", [500, 503, 404, 301])
def test_rule_30_a_status_but_200_is_failed_whatever_the_body(reader, app, status):
    app.answer(Reply(status, b'{"status": "ok"}'))
    answer = reader.read()
    assert answer.answer is Answer.FAILED
    assert str(status) in answer.reason


def test_rule_30_a_body_past_the_senders_limit_is_couldnt_check(reader, app):
    app.raises = BodyTooLarge("made-up text")
    answer = reader.read()
    assert answer.answer is Answer.COULDNT_CHECK
    assert "BodyTooLarge" in answer.reason
    assert "made-up text" not in answer.reason


CALL_MALFORMED = malformed_replies(MARKER)


@pytest.mark.parametrize("text", CALL_MALFORMED.values(), ids=CALL_MALFORMED.keys())
def test_rule_30_a_call_reply_of_another_shape_is_couldnt_check_and_never_raises(text):
    answer = read_reply(text, HOST, PATH)
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason in REASONS
    assert MARKER not in answer.reason


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"host": "other.example.test"}, NOT_ASKED),
        ({"path": "/healthz"}, NOT_ASKED),
        ({"reason": "the app is down"}, NOT_ITS_KEYS),
    ],
)
@pytest.mark.parametrize("answer", ["passed", "failed"])
def test_rule_30_a_passed_or_failed_call_reply_off_the_ask_or_its_keys_is_couldnt_check(
    answer, changed, reason
):
    text = call_reply(answer, **changed)
    assert read_reply(text, HOST, PATH) == HealthAnswer(Answer.COULDNT_CHECK, reason=reason)
