"""Rule 23, the set ask's part: the landlord credential goes only where it's used, and the value
only into the ask's body.

The credential goes only into the Authorization header. Neither it nor the value set ever shows in
an answer, a reason, a reply's text, or a `repr`, including when the landlord echoes them back. The
set's call never puts a couldn't check's reason in its reply, and no reply's text reaches the
reason its read gives.
"""

import pytest

from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    CredentialAnswer,
)
from sds.identity_and_secrets.landlord_set import (
    NAME_KEY,
    SET_STATUS,
    VALUE_KEY,
    SetAnswer,
    SetVariable,
)
from sds.identity_and_secrets.set_call import COULDNT_SET, read_reply
from sds.identity_and_secrets.set_call import reply as call_reply
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, RESOURCE_NAME, reply
from tests.identity_and_secrets.landlord.set.conftest import VALUE, VARIABLE, malformed


def _echoes(echo: str) -> list[tuple[int, object]]:
    """Replies that echo `echo` back, each in a place a reason could quote."""
    return [
        (SET_STATUS, {RESOURCE: echo, NAME_KEY: VARIABLE}),
        (SET_STATUS, {RESOURCE: RESOURCE_NAME, NAME_KEY: echo}),
        (SET_STATUS, {RESOURCE: RESOURCE_NAME, NAME_KEY: VARIABLE, VALUE_KEY: echo}),
        (SET_STATUS, {RESOURCE: RESOURCE_NAME, NAME_KEY: VARIABLE, echo: echo}),
        (SET_STATUS, echo.encode()),
        (REFUSED_STATUS, {REFUSED_KEY: echo}),
        (401, {"error": f"unknown credential {echo}"}),
        (500, f"Traceback: {echo}".encode()),
    ]


ECHOES = _echoes(CREDENTIAL) + _echoes(VALUE)


def _shows_none(*texts: str) -> None:
    for text in texts:
        assert CREDENTIAL not in text
        assert VALUE not in text


def test_rule_23_the_credential_goes_only_in_the_authorization_header(set_variable, landlord):
    set_variable()
    [sent] = landlord.sent
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    others = [value for name, value in sent.headers.items() if name != "Authorization"]
    assert all(CREDENTIAL not in text for text in (sent.url, *others))
    assert CREDENTIAL.encode() not in (sent.body or b"")


def test_rule_23_the_value_goes_only_in_the_body(set_variable, landlord):
    set_variable()
    [sent] = landlord.sent
    assert VALUE not in sent.url
    assert all(VALUE not in text for text in sent.headers.values())
    assert sent.json == {RESOURCE: RESOURCE_NAME, NAME_KEY: VARIABLE, VALUE_KEY: VALUE}


def test_rule_23_a_set_answer_and_the_callers_repr_show_neither(caller, set_variable):
    answer = set_variable()
    assert answer.answer is SetVariable.SET
    _shows_none(repr(answer), str(answer), repr(caller), str(caller))


@pytest.mark.parametrize(("status", "body"), ECHOES)
def test_rule_23_a_reply_that_echoes_the_credential_or_the_value_shows_neither(
    set_variable, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = set_variable()
    assert answer.answer is SetVariable.COULDNT_CHECK
    _shows_none(repr(answer), str(answer), answer.reason)


def test_rule_23_a_credential_source_whose_reason_holds_the_value_shows_none_of_it(
    set_variable, placed, landlord
):
    placed.answer = CredentialAnswer(Read.COULDNT_CHECK, reason=f"bad file: {CREDENTIAL}")
    answer = set_variable()
    assert answer.answer is SetVariable.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_a_credential_source_that_raises_with_the_value_shows_none_of_it(
    set_variable, placed
):
    placed.raises = OSError(f"could not open {CREDENTIAL}")
    _shows_none(set_variable().reason)


def test_rule_23_a_sender_that_raises_with_either_shows_neither(set_variable, landlord):
    landlord.raises = ConnectionError(f"reset while sending Bearer {CREDENTIAL} and {VALUE}")
    answer = set_variable()
    assert answer.answer is SetVariable.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


def test_rule_23_the_guard_refusing_a_value_that_holds_the_credential_shows_neither(
    set_variable, landlord
):
    answer = set_variable(value=f"{VALUE} {CREDENTIAL}")
    assert answer.answer is SetVariable.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_the_calls_reply_never_holds_a_couldnt_check_reason(set_variable, landlord):
    landlord.answer(reply(500, f"Traceback: Bearer {CREDENTIAL} {VALUE}".encode()))
    answer = set_variable()
    text = call_reply(RESOURCE_NAME, VARIABLE, answer)
    _shows_none(text, read_reply(text, RESOURCE_NAME, VARIABLE).reason)
    echoed = SetAnswer(SetVariable.COULDNT_CHECK, reason=f"the landlord said {CREDENTIAL} {VALUE}")
    text = call_reply(RESOURCE_NAME, VARIABLE, echoed)
    _shows_none(text)
    assert read_reply(text, RESOURCE_NAME, VARIABLE).reason == COULDNT_SET


@pytest.mark.parametrize("answer", [SetVariable.SET, SetVariable.REFUSED])
def test_rule_23_the_calls_reply_never_holds_the_value(set_variable, landlord, answer):
    if answer is SetVariable.REFUSED:
        landlord.repositories = {}
    given = set_variable()
    assert given.answer is answer
    _shows_none(call_reply(RESOURCE_NAME, VARIABLE, given))


ECHOED = malformed(CREDENTIAL) | {
    f"{key}, the value": text for key, text in malformed(VALUE).items()
}


@pytest.mark.parametrize("text", ECHOED.values(), ids=ECHOED.keys())
def test_rule_23_no_call_replys_text_reaches_the_reason_its_read_gives(text):
    answer = read_reply(text, RESOURCE_NAME, VARIABLE)
    assert answer.answer is SetVariable.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize("mark", ['"', "\\"])
def test_rule_23_a_value_holding_a_credential_json_would_escape_is_never_sent(
    set_variable, landlord, placed, mark
):
    credential = CREDENTIAL
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(credential))
    landlord.credential = credential
    answer = set_variable(value=f"{VALUE} {credential}{mark}tail")
    assert answer.answer is SetVariable.COULDNT_CHECK
    assert "holds the landlord credential" in answer.reason
    assert credential not in answer.reason
    _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_a_value_holding_a_credential_of_its_shape_is_never_sent(
    set_variable, landlord, placed
):
    credential = "sds" + "l_" + "A" * 43
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(credential))
    landlord.credential = credential
    value = f"{VALUE}-{credential}-tail"
    answer = set_variable(value=value)
    assert answer.answer is SetVariable.COULDNT_CHECK
    for text in (repr(answer), answer.reason):
        assert value not in text
        assert credential not in text
    assert landlord.sent == []
