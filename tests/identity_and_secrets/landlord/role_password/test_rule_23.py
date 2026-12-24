"""Rule 23: a secret never appears in a log or an answer. The password itself never leaves the
instance: the ask holds its verifier, and no answer or error repeats either."""

import pytest

from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.role_password.conftest import PASSWORD, RECORD, VERIFIER


def test_rule_23_the_ask_never_holds_the_password_and_no_answer_repeats_its_verifier(
    passwords, landlord, capsys
):
    echo = {"resource": RECORD, "verifier": VERIFIER.reveal()}
    for given in (reply(200, {"resource": RECORD}), reply(200, echo), reply(500, echo)):
        landlord.answer(given)
        answer = passwords.change(RECORD, VERIFIER)
        assert VERIFIER.reveal() not in repr(answer)

    assert all(PASSWORD.reveal().encode() not in sent.body for sent in landlord.sent)
    said = capsys.readouterr()
    assert VERIFIER.reveal() not in said.out + said.err


def test_rule_23_a_value_refused_before_its_sent_isnt_repeated(passwords):
    with pytest.raises(ValueError) as refusal:
        passwords.change(RECORD, SecretValue(PASSWORD.reveal()))

    assert PASSWORD.reveal() not in str(refusal.value)
