"""Rule 30, the running-commit read's part: the app's reply is checked before it's used.

Only a 200 whose body is one JSON object, with each key named once and no constant JSON doesn't
have, holding the field the model names with 40 lowercase hex characters as text, is reported.
Everything else is couldn't check, with a reason that never repeats the app's text.
"""

import pytest

from sds.identity_and_secrets.https_sender import BodyTooLarge
from sds.identity_and_secrets.outbound import Reply
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.modules.running_commit.call import NOT_A_COMMIT, NOT_ASKED, REASONS, read_reply
from sds.modules.running_commit.replies import COMMIT_FIELD
from tests.modules.running_commit.conftest import (
    COMMIT,
    HOST,
    MARKER,
    PATH,
    call_reply,
    malformed_replies,
    reply_with,
    running,
)


def _couldnt_check(reader, app, reply) -> str:
    app.answer(reply)
    answer = reader.read()
    assert answer.answer is Report.COULDNT_CHECK
    assert answer.commit is None
    assert answer.reason
    return answer.reason


def test_rule_30_a_reply_with_another_status_is_couldnt_check(reader, app):
    reason = _couldnt_check(reader, app, reply_with(running(), status=201))
    assert "201" in reason


def test_rule_30_a_503_holding_a_well_formed_commit_is_couldnt_check(reader, app, waits):
    reason = _couldnt_check(reader, app, reply_with(running(), status=503))
    assert "503" in reason
    # The guard tried the GET again on 503; the read adds no tries of its own.
    assert len(app.sent) == 3
    assert len(waits) == 2


@pytest.mark.parametrize("status", [204, 404, 500])
def test_rule_30_any_status_but_200_is_couldnt_check_even_holding_the_field(reader, app, status):
    _couldnt_check(reader, app, reply_with(running(), status=status))
    assert len(app.sent) == 1


def test_rule_30_an_empty_body_is_couldnt_check(reader, app):
    _couldnt_check(reader, app, Reply(200, b""))


def test_rule_30_a_body_that_isnt_json_is_couldnt_check(reader, app):
    _couldnt_check(reader, app, Reply(200, b"<html>ok</html>"))


def test_rule_30_a_body_that_isnt_utf_8_is_couldnt_check(reader, app):
    _couldnt_check(reader, app, Reply(200, b'{"\xff": 1}'))


@pytest.mark.parametrize("body", [[COMMIT], COMMIT, None, 7])
def test_rule_30_a_body_that_isnt_one_json_object_is_couldnt_check(reader, app, body):
    _couldnt_check(reader, app, reply_with(body))


def test_rule_30_two_json_values_in_one_body_is_couldnt_check(reader, app):
    one = reply_with(running()).body
    _couldnt_check(reader, app, Reply(200, one + one))


def test_rule_30_a_key_named_twice_is_couldnt_check(reader, app):
    body = f'{{"{COMMIT_FIELD}": "{COMMIT}", "{COMMIT_FIELD}": "{COMMIT}"}}'
    _couldnt_check(reader, app, Reply(200, body.encode()))


def test_rule_30_a_key_named_twice_inside_another_field_is_couldnt_check(reader, app):
    body = f'{{"{COMMIT_FIELD}": "{COMMIT}", "checks": {{"db": 1, "db": 2}}}}'
    _couldnt_check(reader, app, Reply(200, body.encode()))


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_rule_30_a_constant_json_doesnt_have_is_couldnt_check(reader, app, constant):
    body = f'{{"{COMMIT_FIELD}": "{COMMIT}", "uptime": {constant}}}'
    _couldnt_check(reader, app, Reply(200, body.encode()))


def test_rule_30_a_body_nested_past_what_can_be_read_is_couldnt_check(reader, app):
    deep = "[" * 100_000 + "]" * 100_000
    body = f'{{"{COMMIT_FIELD}": "{COMMIT}", "deep": {deep}}}'
    _couldnt_check(reader, app, Reply(200, body.encode()))


def test_rule_30_a_body_past_the_senders_limit_is_couldnt_check(reader, app):
    app.raises = BodyTooLarge("made-up text")
    answer = reader.read()
    assert answer.answer is Report.COULDNT_CHECK
    assert "BodyTooLarge" in answer.reason
    assert "made-up text" not in answer.reason


def test_rule_30_a_missing_field_is_couldnt_check(reader, app):
    _couldnt_check(reader, app, reply_with({"commit": COMMIT, "sha": COMMIT}))


@pytest.mark.parametrize("value", [None, 7, [COMMIT], {"id": COMMIT}, True])
def test_rule_30_a_value_that_isnt_text_is_couldnt_check(reader, app, value):
    _couldnt_check(reader, app, reply_with(running(value)))


def test_rule_30_an_uppercase_hex_commit_is_couldnt_check(reader, app):
    _couldnt_check(reader, app, reply_with(running(COMMIT.upper())))


@pytest.mark.parametrize("value", [COMMIT[:7], COMMIT[:39], COMMIT + "0", ""])
def test_rule_30_a_commit_of_another_length_is_couldnt_check(reader, app, value):
    _couldnt_check(reader, app, reply_with(running(value)))


@pytest.mark.parametrize("value", [COMMIT[:39] + "g", f" {COMMIT}", f"{COMMIT}\n"])
def test_rule_30_a_commit_holding_another_character_is_couldnt_check(reader, app, value):
    _couldnt_check(reader, app, reply_with(running(value)))


def test_rule_30_a_well_formed_reply_is_reported(reader, app):
    app.answer(reply_with(running()))
    answer = reader.read()
    assert answer.answer is Report.REPORTED
    assert answer.commit == COMMIT


CALL_MALFORMED = malformed_replies(MARKER)


@pytest.mark.parametrize("text", CALL_MALFORMED.values(), ids=CALL_MALFORMED.keys())
def test_rule_30_a_call_reply_of_another_shape_is_couldnt_check_and_never_raises(text):
    answer = read_reply(text, HOST, PATH)
    assert answer.answer is Report.COULDNT_CHECK
    assert answer.reason in REASONS
    assert MARKER not in answer.reason


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"host": "other.example.test"}, NOT_ASKED),
        ({"path": "/version.json"}, NOT_ASKED),
        ({"commit": COMMIT.upper()}, NOT_A_COMMIT),
        ({"commit": COMMIT[:39]}, NOT_A_COMMIT),
        ({"commit": None}, NOT_A_COMMIT),
    ],
)
def test_rule_30_a_reported_call_reply_off_the_ask_or_the_commits_shape_is_couldnt_check(
    changed, reason
):
    text = call_reply("reported", **({"commit": COMMIT} | changed))
    assert read_reply(text, HOST, PATH) == RunningCommitAnswer(Report.COULDNT_CHECK, reason=reason)
