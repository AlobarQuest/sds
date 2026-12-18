"""Rule 30: what arrives from outside SDS is checked before it's used. The client's answer to an
onboarding holds their signed login token, checked as for any answer (D-106): a token made for
another audience, naming another login, or expired, is refused as the login's, and nothing is
recorded.

The real login token checker and its made-up login service are `tests/identity_and_secrets/
conftest.py`'s, taken as they are, in place of the checker that knows one token.
"""

import time

import pytest

from tests.identity_and_secrets.conftest import checker, keys_sender, login_service, outbound

__all__ = ["checker", "keys_sender", "login_service", "outbound"]


@pytest.fixture
def token(login_service):
    return login_service.token()


@pytest.fixture(params=["another audience", "another login", "expired"])
def other_token(request, login_service):
    claims = {
        "another audience": login_service.claims(aud="made-up-wardens-system-wide-view"),
        "another login": login_service.claims(sub="made-up-login-of-the-warden"),
        "expired": login_service.claims(exp=int(time.time()) - 600, iat=int(time.time()) - 900),
    }[request.param]
    return login_service.token(claims)


def test_rule_30_the_clients_own_token_is_stored(post, onboarding_body, answers):
    response = post("/answers", onboarding_body())
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    assert len(answers()) == 1


def test_rule_30_another_audience_login_or_an_expired_token_is_refused_and_records_nothing(
    post, headers, other_token, onboarding_body, answers
):
    sent = headers(authorization=f"Bearer {other_token.reveal()}")
    response = post("/answers", onboarding_body(), sent_headers=sent)
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert answers() == []
