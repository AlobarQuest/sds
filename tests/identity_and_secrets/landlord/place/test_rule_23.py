"""Rule 23, the place ask's part: the secret value goes from the caller only into the ask's body.

The value never shows in an answer, a reason, a `repr`, a log line, or an exception's text, and
it's never on a command line: nothing here runs one. The landlord credential goes only into the
Authorization header. Neither shows when the landlord echoes it back.
"""

import logging

import pytest
import structlog

from sds.identity_and_secrets.landlord_place import PLACED_STATUS, Place
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, RESOURCE
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.place.conftest import CONTAINER, SECRET_NAME, VALUE


def _echoes(echo: str) -> list[tuple[int, object]]:
    return [
        (PLACED_STATUS, {RESOURCE: CONTAINER, NAME_KEY: SECRET_NAME, VALUE_KEY: echo}),
        (PLACED_STATUS, {RESOURCE: echo, NAME_KEY: SECRET_NAME}),
        (PLACED_STATUS, echo.encode()),
        (REFUSED_STATUS, {REFUSED_KEY: echo}),
        (500, f"Traceback: {echo}".encode()),
    ]


def _shows_none(*texts: str) -> None:
    for text in texts:
        assert VALUE not in text
        assert CREDENTIAL not in text


def test_rule_23_the_value_goes_only_in_the_body_and_the_credential_only_in_the_header(
    place, landlord
):
    place()
    [sent] = landlord.sent
    assert sent.json[VALUE_KEY] == VALUE
    _shows_none(sent.url, *(v for k, v in sent.headers.items() if k != "Authorization"))
    assert CREDENTIAL.encode() not in (sent.body or b"")


@pytest.mark.parametrize(("status", "body"), _echoes(VALUE) + _echoes(CREDENTIAL))
def test_rule_23_a_reply_that_echoes_the_value_or_the_credential_shows_neither(
    place, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = place()
    assert answer.answer is Place.COULDNT_CHECK
    _shows_none(repr(answer), str(answer), answer.reason)


def test_rule_23_a_sender_that_raises_with_the_value_shows_none_of_it(place, landlord):
    landlord.raises = ConnectionError(f"reset while sending {VALUE} with Bearer {CREDENTIAL}")
    answer = place()
    assert answer.answer is Place.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


def test_rule_23_a_bad_ask_raises_in_words_that_never_hold_the_value(place):
    for bad in ({"name": "Not A Name"}, {"value": SecretValue("-".join([VALUE] * 2000))}):
        with pytest.raises(ValueError) as raised:
            place(**bad)
        _shows_none(str(raised.value), repr(raised.value))


def test_rule_23_the_answer_and_the_callers_repr_never_hold_the_value(caller, place):
    answer = place()
    _shows_none(repr(answer), str(answer), repr(caller))


def test_rule_23_no_log_line_holds_the_value(place, landlord, caplog):
    caplog.set_level(logging.DEBUG)
    with structlog.testing.capture_logs() as logged:
        place()
        landlord.raises = TimeoutError(VALUE)
        place()
    _shows_none(caplog.text, repr(logged))
