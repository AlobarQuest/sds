"""HQ decision D-128, with the real checkers `login_checkers` builds: the Warden's read takes only
the Warden's login on a token for the Warden's view, and the client's read refuses that token. The
application is built with each checker in the place the builder names, so a swap fails here."""

from tests.instance.web.wardens_read.conftest import LOGIN_REFUSED, WARDENS_RECORD
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE


def answered(response):
    return response.status_code, response.json()


def test_the_wardens_token_reads_every_work(read, at_decide):
    at_decide("work-a")
    response = read()
    assert response.status_code == 200
    assert [work["work"] for work in response.json()["works"]] == ["work-a"]


def test_the_clients_token_is_refused_on_the_wardens_read(read, headers, at_decide, token):
    at_decide("work-a")
    assert answered(read(sent_headers=headers(token=token))) == (400, LOGIN_REFUSED)


def test_the_wardens_token_is_refused_on_the_clients_read(read, at_decide):
    at_decide("work-a")
    assert answered(read("/record")) == (400, LOGIN_REFUSED)


def test_the_wardens_login_on_the_clients_audience_is_refused(
    read, headers, at_decide, login_service
):
    at_decide("work-a")
    mixed = login_service.token(login_service.claims(sub=THE_WARDENS_LOGIN))
    assert answered(read(WARDENS_RECORD, headers(token=mixed))) == (400, LOGIN_REFUSED)


def test_the_clients_login_on_the_wardens_view_is_refused(read, headers, at_decide, login_service):
    at_decide("work-a")
    mixed = login_service.token(login_service.claims(aud=WARDENS_AUDIENCE))
    assert answered(read(WARDENS_RECORD, headers(token=mixed))) == (400, LOGIN_REFUSED)
