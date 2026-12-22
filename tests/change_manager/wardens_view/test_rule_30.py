"""Rule 30, the Warden's view's part: what arrives is checked before it's used. The Warden's sign-in
checks the ID token for the Warden's view, so the client's token is refused there, and the Warden's
is refused at the client's sign-in; neither begins a session. The instance's reply to the Warden's
read is checked against the read's closed form, as the client's read is."""

from urllib.parse import parse_qs, urlsplit

import pytest

from sds.change_manager.caller import Caller
from sds.change_manager.sign_in_routes import STATE_COOKIE
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.web import wire
from sds.intake.answers import Taken
from tests.change_manager.conftest import CALLBACK_PATH, INSTANCE, MadeUpInstance
from tests.change_manager.wardens_view.conftest import wardens_id_token
from tests.identity_and_secrets.placed_file.conftest import source_of


def test_rule_30_the_clients_id_token_is_refused_at_the_wardens_sign_in(
    wardens_sign_in, login_service, sessions, wardens_sessions
):
    response = wardens_sign_in(lambda nonce: login_service.token(login_service.claims(nonce=nonce)))
    assert response.status_code == 403
    assert (len(sessions), len(wardens_sessions)) == (0, 0)


def test_rule_30_the_wardens_id_token_is_refused_at_the_clients_sign_in(
    change_manager, made_up_login_service, login_service, sessions, wardens_sessions
):
    start = change_manager.get("/sign-in")
    query = parse_qs(urlsplit(start.headers["location"]).query)
    state, nonce = query["state"][0], query["nonce"][0]
    made_up_login_service.gives_token(wardens_id_token(login_service, nonce))
    change_manager.cookies.clear()
    response = change_manager.get(
        CALLBACK_PATH,
        params={"state": state, "code": "made-up-code-1"},
        headers={"Cookie": f"{STATE_COOKIE}={start.cookies[STATE_COOKIE]}"},
    )
    assert response.status_code == 403
    assert (len(sessions), len(wardens_sessions)) == (0, 0)


@pytest.mark.parametrize(
    "body", [{"works": []}, {"works": [], "unread": [], "more": []}, b"not json"], ids=repr
)
def test_rule_30_a_wardens_read_reply_not_in_its_form_couldnt_check(
    credential, wardens_token, body
):
    instance = MadeUpInstance()
    instance.replies(200, body)
    caller = Caller(INSTANCE, Outbound(instance, sleep=lambda _s: None), source_of(credential))
    read = caller.wardens_read(wardens_token)
    assert read.taken is Taken.COULDNT_CHECK
    assert read.works == ()
    [(_method, url, _headers, _body)] = instance.sent
    assert url.endswith(wire.WARDENS_RECORD)
