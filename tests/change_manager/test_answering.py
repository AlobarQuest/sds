"""The answer: one `POST` to the instance's answers path, with both secrets in their headers and
exactly the answer's fields, built from the version the read gave, and sent once."""

import json

import pytest

from sds.change_manager.caller import Choice
from sds.instance.web import wire
from sds.intake.answers import Taken
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.change_manager.conftest import INSTANCE, WORK

STORED = {wire.TAKEN: Taken.STORED.value}


@pytest.fixture
def version(caller, instance, token, read_body):
    instance.replies(200, read_body)
    [work] = caller.read(token).works
    instance.sent.clear()
    instance.replies(200, STORED)
    return work.versions[0]


def sent_body(instance):
    [(_method, _url, _headers, body)] = instance.sent
    return json.loads(body)


def test_the_answer_goes_to_the_answers_path_with_both_secrets(
    caller, instance, token, credential_text, version
):
    caller.answer(token, version, Choice.APPROVE)
    [(method, url, headers, _body)] = instance.sent
    assert (method, url) == ("POST", f"https://{INSTANCE}{wire.ANSWERS}")
    assert headers["Authorization"] == f"Bearer {token.reveal()}"
    assert headers[wire.CREDENTIAL_HEADER] == credential_text
    assert headers["Content-Type"] == "application/json"


def test_the_body_holds_exactly_the_answers_fields(caller, instance, token, version):
    caller.answer(token, version, Choice.APPROVE)
    assert set(sent_body(instance)) == wire.ANSWER_FIELDS


@pytest.mark.parametrize(
    ("choice", "reason"),
    [(Choice.APPROVE, None), (Choice.REFUSE, None), (Choice.REFUSE, "Not this month, é.")],
)
def test_the_body_names_the_version_the_choice_and_the_reason(
    caller, instance, token, version, choice, reason
):
    caller.answer(token, version, choice, reason)
    body = sent_body(instance)
    assert body[wire.WORK] == WORK
    assert body[wire.NUMBER] == 1
    assert body[wire.ANSWER] == choice.value
    assert body[wire.REASON] == reason


def test_the_fingerprint_sent_is_the_one_the_caller_computed(caller, instance, token, version):
    caller.answer(token, version, Choice.APPROVE)
    computed = wire.FINGERPRINT_PREFIX + fingerprint(VERSION).sha256
    assert version.fingerprint == fingerprint(VERSION)
    assert sent_body(instance)[wire.FINGERPRINT] == computed


def test_the_choices_are_the_wires():
    assert {choice.value for choice in Choice} == {wire.APPROVE, wire.REFUSE}


def test_a_post_with_no_reply_is_sent_once_and_couldnt_check(caller, instance, token, version):
    instance.raises = OSError("no route")
    given = caller.answer(token, version, Choice.APPROVE)
    assert given.taken is Taken.COULDNT_CHECK
    assert len(instance.sent) == 1


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_post_that_meets_a_gateway_error_is_sent_once(caller, instance, token, version, status):
    instance.replies(status, {})
    assert caller.answer(token, version, Choice.APPROVE).taken is Taken.COULDNT_CHECK
    assert len(instance.sent) == 1


def test_a_read_is_a_get_with_both_secrets_and_no_body(caller, instance, token, credential_text):
    instance.replies(
        200, {wire.WORKS: [], wire.UNREAD: [], wire.ONBOARDINGS: [], wire.EXPOSURES: []}
    )
    caller.read(token)
    [(method, url, headers, body)] = instance.sent
    assert (method, url, body) == ("GET", f"https://{INSTANCE}{wire.RECORD}", None)
    assert headers["Authorization"] == f"Bearer {token.reveal()}"
    assert headers[wire.CREDENTIAL_HEADER] == credential_text


def test_a_choice_that_isnt_one_is_refused_before_anything_is_sent(
    caller, instance, token, version
):
    with pytest.raises(ValueError, match="choice"):
        caller.answer(token, version, "approve")
    assert instance.sent == []


def test_a_reason_that_isnt_text_is_refused_before_anything_is_sent(
    caller, instance, token, version
):
    with pytest.raises(ValueError, match="reason"):
        caller.answer(token, version, Choice.REFUSE, 7)
    assert instance.sent == []


def test_a_token_that_isnt_a_secrets_value_is_refused_before_anything_is_sent(
    caller, instance, token, version
):
    for call in (
        lambda: caller.read(token.reveal()),
        lambda: caller.answer(token.reveal(), version, Choice.APPROVE),
    ):
        with pytest.raises(ValueError, match="token"):
            call()
    assert instance.sent == []
