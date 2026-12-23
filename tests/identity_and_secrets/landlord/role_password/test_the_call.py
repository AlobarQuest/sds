"""What the caller sends to change a role's password, and what it takes each reply as."""

import pytest

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH, RolePassword
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.role_password.conftest import RECORD, VERIFIER


def test_the_ask_names_the_record_and_holds_the_verifier(passwords, landlord):
    landlord.answer(reply(200, {"resource": RECORD}))

    assert passwords.change(RECORD, VERIFIER).answer is RolePassword.CHANGED
    [sent] = landlord.sent
    assert (sent.method, sent.path) == ("POST", ROLE_PASSWORD_PATH)
    assert sent.json == {"resource": RECORD, "verifier": VERIFIER.reveal()}


def test_the_landlords_refusal_is_refused(passwords, landlord):
    landlord.answer(reply(403, {"refused": Refusal.NOT_ON_THE_LIST.value}))

    answer = passwords.change(RECORD, VERIFIER)
    assert (answer.answer, answer.refusal) == (RolePassword.REFUSED, Refusal.NOT_ON_THE_LIST)


def test_a_name_of_another_shape_is_refused_and_nothing_is_sent(passwords, landlord):
    assert passwords.change("Not A Name", VERIFIER).refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []


@pytest.mark.parametrize(
    "given",
    [
        reply(200, {"resource": "another-record"}),
        reply(200, {"resource": RECORD, "more": 1}),
        reply(403, {"refused": "made-up words"}),
        reply(404, {"error": "not found"}),
        reply(503, b"made-up words"),
    ],
)
def test_any_other_reply_is_couldnt_check_and_isnt_repeated(passwords, landlord, given):
    landlord.answer(given)

    answer = passwords.change(RECORD, VERIFIER)
    assert answer.answer is RolePassword.COULDNT_CHECK and "made-up words" not in answer.reason


def test_a_reply_that_never_came_is_couldnt_check(passwords, landlord):
    landlord.raises = TimeoutError("made-up words")

    answer = passwords.change(RECORD, VERIFIER)
    assert answer.answer is RolePassword.COULDNT_CHECK and "made-up words" not in answer.reason


def test_a_value_that_isnt_a_verifier_is_never_sent(passwords, landlord):
    with pytest.raises(ValueError):
        passwords.change(RECORD, SecretValue("a-made-up-password"))
    assert landlord.sent == []
