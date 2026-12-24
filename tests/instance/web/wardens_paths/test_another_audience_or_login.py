"""HQ decisions D-128 and D-131, with the real login token checkers: the Warden's path takes only
the Warden's login on a token made for the Warden's system-wide view, and the client's paths refuse
that token. Change Manager's credential opens both.

The client's checker and its made-up login service are `tests/identity_and_secrets/conftest.py`'s,
and the Warden's checker, on the same login service, is `tests/identity_and_secrets/wardens_login/
conftest.py`'s, each taken as it is. The application is built with each checker in its own place,
so a test here fails if the two were swapped.

The D-128 cases already on the client's paths are a token for the Warden's view with the client's
login, a token for both audiences, a token for the client's Change Manager with the Warden's login,
and a token with no login (`../client_paths/test_another_audience_or_login.py` and
`../client_paths/reading/test_another_audience_or_login.py`). The case added here is the Warden's
own token: the Warden's view and the Warden's login together.
"""

import pytest

from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Answered, Closed
from tests.identity_and_secrets.conftest import checker, keys_sender, login_service, outbound
from tests.identity_and_secrets.wardens_login.conftest import (
    THE_WARDENS_LOGIN,
    read_wardens_settings,
    wardens_checker,
    wardens_token,
)

__all__ = [
    "checker",
    "keys_sender",
    "login_service",
    "outbound",
    "read_wardens_settings",
    "wardens_checker",
    "wardens_token",
]
LOGIN_REFUSED = (400, {"taken": "refused", "refusal": "LOGIN_REFUSED"})
STORED = (200, {"taken": "stored"})


@pytest.fixture
def token(login_service):
    """The client's own token: the client's Change Manager, and the client's login."""
    return login_service.token()


@pytest.fixture
def clients_audience_wardens_login(login_service):
    return login_service.token(login_service.claims(sub=THE_WARDENS_LOGIN))


def answered(response):
    return response.status_code, response.json()


def bearer(headers, token):
    return headers(authorization=f"Bearer {token.reveal()}")


def entries_of(record, work, kind):
    return [entry for entry in record.entries(work) if type(entry) is kind]


def test_the_wardens_token_closes_and_names_the_warden(close, headers, came, record, wardens_token):
    assert answered(close(sent_headers=bearer(headers, wardens_token))) == STORED
    [entry] = entries_of(record, came.work, Closed)
    assert entry.by == Actor(ActorKind.WARDEN, THE_WARDENS_LOGIN)


def test_d131_a_the_clients_token_is_refused_on_the_wardens_path_for_its_audience(
    close, came, record, wardens_checker, token
):
    assert answered(close()) == LOGIN_REFUSED
    assert entries_of(record, came.work, Closed) == []
    # The reason stays off the wire (rule 23); the path's own answer names it.
    arrival = CloseArrival(came.work, token, came.now)
    answer = close_the_work(record, wardens_checker, arrival, limits=came.limits)
    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.LOGIN_REFUSED)
    why = LoginRefusal.NOT_FOR_THIS_AUDIENCE.value
    assert answer.reason == f"{Refusal.LOGIN_REFUSED.value}: {why}"


def test_d128_b_the_wardens_login_on_the_clients_audience_is_refused_on_the_wardens_path(
    close, headers, came, record, clients_audience_wardens_login
):
    response = close(sent_headers=bearer(headers, clients_audience_wardens_login))
    assert answered(response) == LOGIN_REFUSED
    assert entries_of(record, came.work, Closed) == []


def test_the_clients_token_answers_on_the_answer_path(post, at_decide, answer_body):
    assert answered(post("/answers", answer_body())) == STORED


def test_the_wardens_token_is_refused_on_the_answer_path(
    post, headers, at_decide, answer_body, record, wardens_token
):
    response = post("/answers", answer_body(), sent_headers=bearer(headers, wardens_token))
    assert answered(response) == LOGIN_REFUSED
    assert entries_of(record, at_decide.work, Answered) == []


def test_the_wardens_token_is_refused_on_the_request_path(
    post, headers, request_body, record, wardens_token
):
    body = request_body()
    response = post("/requests", body, sent_headers=bearer(headers, wardens_token))
    assert answered(response) == LOGIN_REFUSED
    assert record.entries(body["name"]) == ()


def test_the_wardens_token_is_refused_on_the_read_route(client, headers, wardens_token):
    response = client.get("/record?page=1", headers=bearer(headers, wardens_token))
    assert answered(response) == LOGIN_REFUSED
