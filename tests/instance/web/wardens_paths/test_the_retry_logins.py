"""HQ decisions D-128 and D-131 for `POST /retries`, with the real login token checkers: the
Warden's own token retries and names the Warden, and the client's token is refused for its audience.

The checkers and the login service are taken as `test_another_audience_or_login.py` takes them.
"""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Retried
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


@pytest.fixture
def token(login_service):
    """The client's own token: the client's Change Manager, and the client's login."""
    return login_service.token()


def answered(response):
    return response.status_code, response.json()


def retries_of(record, work):
    return [entry for entry in record.entries(work) if type(entry) is Retried]


def test_the_wardens_token_retries_and_names_the_warden(
    retry, headers, flow, stuck_work, record, wardens_token
):
    sent = headers(authorization=f"Bearer {wardens_token.reveal()}")
    assert answered(retry(sent_headers=sent)) == (200, {"taken": "stored"})
    [entry] = retries_of(record, flow.work)
    assert entry.by == Actor(ActorKind.WARDEN, THE_WARDENS_LOGIN)


def test_the_clients_token_is_refused_and_adds_nothing(retry, flow, stuck_work, record):
    assert answered(retry()) == (400, {"taken": "refused", "refusal": "LOGIN_REFUSED"})
    assert retries_of(record, flow.work) == []
