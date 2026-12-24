"""HQ decision D-128: the client's paths refuse the Warden's login. A token made for another
audience, such as the Warden's system-wide view, or naming another login, is refused on each path as
its login's, and adds nothing.

The real login token checker and its made-up login service are `tests/identity_and_secrets/
conftest.py`'s, taken as they are, in place of the checker that knows one token.
"""

import pytest

from sds.orchestrator.entries import Answered, Cancelled
from tests.identity_and_secrets.conftest import checker, keys_sender, login_service, outbound

__all__ = ["checker", "keys_sender", "login_service", "outbound"]
WARDENS_VIEW = "made-up-wardens-system-wide-view"
WARDENS_LOGIN = "made-up-login-of-the-warden"


@pytest.fixture
def token(login_service):
    return login_service.token()


@pytest.fixture(params=["the Warden's view", "both audiences", "the Warden's login", "no login"])
def other_token(request, login_service):
    claims = {
        "the Warden's view": login_service.claims(aud=WARDENS_VIEW),
        "both audiences": login_service.claims(aud=[WARDENS_VIEW, "made-up-change-manager-client"]),
        "the Warden's login": login_service.claims(sub=WARDENS_LOGIN),
        "no login": login_service.claims(sub=None),
    }[request.param]
    return login_service.token(claims)


def test_the_right_token_is_stored_on_both_paths(post, at_decide, answer_body, request_body):
    assert post("/answers", answer_body()).json() == {"taken": "stored"}
    assert post("/requests", request_body()).json() == {"taken": "stored"}


def test_another_audience_or_login_is_refused_on_the_answer_path(
    post, headers, other_token, at_decide, answer_body, record
):
    sent = headers(authorization=f"Bearer {other_token.reveal()}")
    response = post("/answers", answer_body(), sent_headers=sent)
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert [entry for entry in record.entries(at_decide.work) if type(entry) is Answered] == []


def test_another_audience_or_login_is_refused_on_the_cancel_path(
    post, headers, other_token, at_decide, record
):
    """Another client's person has another login, and the Warden another audience and login."""
    sent = headers(authorization=f"Bearer {other_token.reveal()}")
    response = post("/cancels", {"work": at_decide.work}, sent_headers=sent)
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert [entry for entry in record.entries(at_decide.work) if type(entry) is Cancelled] == []
    assert post("/cancels", {"work": at_decide.work}).json() == {"taken": "stored"}


def test_another_audience_or_login_is_refused_on_the_request_path(
    post, headers, other_token, request_body, record
):
    body = request_body()
    sent = headers(authorization=f"Bearer {other_token.reveal()}")
    response = post("/requests", body, sent_headers=sent)
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert record.entries(body["name"]) == ()
