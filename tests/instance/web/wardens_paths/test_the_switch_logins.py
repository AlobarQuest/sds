"""HQ decisions D-128 and D-131 for `POST /switches`, with the real login token checkers: the
Warden's own token switches a house rule and names the Warden, and the client's token is refused for
its audience.

The checkers and the login service are taken as `test_the_retry_logins.py` takes them.
"""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.record.onboardings import Onboardings
from tests.identity_and_secrets.conftest import checker, keys_sender, login_service, outbound
from tests.identity_and_secrets.wardens_login.conftest import (
    THE_WARDENS_LOGIN,
    read_wardens_settings,
    wardens_checker,
    wardens_token,
)
from tests.instance.web.parts.conftest import MEMBER, Record, switched
from tests.members_and_directives.changes_in_force.conftest import onboard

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


@pytest.fixture
def member_record():
    record = Record()
    onboard(record, MEMBER)
    return record


@pytest.fixture
def onboardings(member_record):
    return Onboardings(MEMBER.client, member_record, member_record)


def test_the_wardens_token_switches_and_names_the_warden(
    post, headers, member_record, wardens_token
):
    sent = headers(authorization=f"Bearer {wardens_token.reveal()}")
    response = post("/switches", switched(), sent_headers=sent)
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    [entry] = member_record.switches()
    assert entry.by == Actor(ActorKind.WARDEN, THE_WARDENS_LOGIN)


def test_the_clients_token_is_refused_and_adds_nothing(post, member_record):
    response = post("/switches", switched())
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert member_record.switches() == []
