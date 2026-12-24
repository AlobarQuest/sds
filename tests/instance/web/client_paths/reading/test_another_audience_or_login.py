"""HQ decision D-128 on the read route: it refuses the Warden's login. A token made for another
audience, such as the Warden's system-wide view, or naming another login, is refused as its login's,
and reads neither the members nor the record.

The real login token checker and its made-up login service are `tests/identity_and_secrets/
conftest.py`'s, as `../test_another_audience_or_login.py` takes them.
"""

import pytest

from tests.identity_and_secrets.conftest import checker, keys_sender, login_service, outbound
from tests.instance.web.client_paths.conftest import EACH_READ, CountsCalls
from tests.record.reading.conftest import PORTFOLIO, asked_for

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


def test_the_clients_token_reads_the_record(read, make_flow):
    asked_for(make_flow("work-a"))
    response = read()
    assert response.status_code == 200
    assert [work["work"] for work in response.json()["works"]] == ["work-a"]


@pytest.mark.parametrize("path", EACH_READ)
def test_another_audience_or_login_is_refused_and_reads_nothing(
    path, read, readable, headers, other_token, make_flow
):
    asked_for(make_flow("work-a"))
    members, record = CountsCalls(PORTFOLIO), CountsCalls(readable)
    sent = headers(authorization=f"Bearer {other_token.reveal()}")
    response = read(sent, path=path, members=members, record=record)
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )
    assert (members.calls, record.calls) == (0, 0)
