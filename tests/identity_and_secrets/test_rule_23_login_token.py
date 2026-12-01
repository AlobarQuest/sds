"""Rule 23, the login token's part: the token is a credential, so it never shows.

Not in an answer, its reason, or its `repr`; not in an error's text; and never sent anywhere.
No claim's value or key id from the token shows either.
"""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, LoginTokenChecker
from sds.identity_and_secrets.outbound import Reply
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS, LOGIN, by_hand

DISTINCT_LOGIN = "distinct-login-zq7"
DISTINCT_AUDIENCE = "distinct-audience-zq7"
DISTINCT_KEY_ID = "distinct-key-id-zq7"


def _shown(answer) -> str:
    return " ".join([repr(answer), str(answer), answer.reason, repr(answer.refusal)])


def _cases(login_service):
    return [
        login_service.token(login_service.claims(sub=DISTINCT_LOGIN)),
        login_service.token(login_service.claims(aud=DISTINCT_AUDIENCE)),
        login_service.token(kid=DISTINCT_KEY_ID),
        login_service.token(login_service.claims(exp=1)),
        by_hand({"alg": DISTINCT_KEY_ID}, {"sub": DISTINCT_LOGIN}, b""),
    ]


def test_rule_23_no_answer_shows_the_token_or_its_values(checker, login_service):
    for token in _cases(login_service):
        answer = checker.check(token)
        shown = _shown(answer)
        assert answer.answer is Checked.REFUSED
        for part in filter(None, [token.reveal(), *token.reveal().split(".")]):
            assert part not in shown
        for value in [DISTINCT_LOGIN, DISTINCT_AUDIENCE, DISTINCT_KEY_ID]:
            assert value not in shown


@pytest.mark.parametrize(
    "reply",
    [Reply(503, b""), Reply(200, b"not json"), Reply(200, b"{}"), OSError("no route")],
)
def test_rule_23_couldnt_check_shows_no_token(checker, login_service, keys_sender, reply):
    keys_sender.reply = reply
    token = login_service.token(login_service.claims(sub=DISTINCT_LOGIN))
    answer = checker.check(token)
    assert answer.answer is Checked.COULDNT_CHECK
    shown = _shown(answer)
    assert token.reveal() not in shown
    assert DISTINCT_LOGIN not in shown


def test_rule_23_a_token_given_as_text_is_refused_without_repeating_it(checker, login_service):
    text = login_service.token().reveal()
    with pytest.raises(TypeError) as raised:
        checker.check(text)
    assert text not in str(raised.value)


def test_rule_23_the_token_is_never_sent(checker, login_service, keys_sender, outbound):
    token = login_service.token()
    checker.check(token)
    assert outbound.credentials == [None]
    for method, url, headers, body in keys_sender.sent:
        assert token.reveal() not in " ".join([method, url, *headers, *headers.values()])
        assert "Authorization" not in headers
        assert body is None


def test_rule_23_a_bad_setting_is_named_without_repeating_its_value(outbound):
    with pytest.raises(ValueError) as raised:
        LoginTokenChecker(
            issuer=ISSUER,
            keys_address=KEYS_ADDRESS,
            audience=AUDIENCE,
            login=f" {LOGIN}",
            outbound=outbound,
        )
    assert LOGIN not in str(raised.value)
    assert "login" in str(raised.value)
