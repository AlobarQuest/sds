"""Rule 30, the Warden's read's part: the Warden's login token is checked before anything is read,
with the real checker. An expired token, one for another audience, and one with no signature are
refused and read nothing. When the login service's keys can't be fetched, the token couldn't be
checked: the read is couldn't check and gives no work, never a read."""

import time

import pytest

from sds.identity_and_secrets.outbound import Reply
from tests.identity_and_secrets.conftest import RSA_KEY_ID, by_hand
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE
from tests.instance.web.wardens_read.conftest import COULDNT_CHECK, LOGIN_REFUSED


def wardens_claims(login_service, **changed):
    return login_service.claims(aud=WARDENS_AUDIENCE, sub=THE_WARDENS_LOGIN, **changed)


@pytest.fixture
def refused_tokens(login_service):
    an_hour_ago = int(time.time()) - 3600
    return {
        "expired": login_service.token(
            wardens_claims(login_service, exp=an_hour_ago, iat=an_hour_ago - 60)
        ),
        "another audience": login_service.token(
            wardens_claims(login_service, aud="made-up-another-audience")
        ),
        "unsigned": by_hand(
            {"alg": "none", "kid": RSA_KEY_ID}, wardens_claims(login_service), b""
        ),
    }


@pytest.mark.parametrize("case", ["expired", "another audience", "unsigned"])
def test_rule_30_a_token_the_check_refuses_reads_nothing(
    read, headers, at_decide, record, refused_tokens, case
):
    at_decide("work-a")
    reads = record.reads
    response = read(sent_headers=headers(token=refused_tokens[case]))
    assert (response.status_code, response.json()) == (400, LOGIN_REFUSED)
    assert record.reads == reads


@pytest.mark.parametrize(
    "keys", [ConnectionError("made-up unreachable"), Reply(503, b"")], ids=["unreachable", "503"]
)
def test_rule_30_a_login_service_that_cant_be_reached_is_couldnt_check_and_gives_no_work(
    read, at_decide, record, keys_sender, keys
):
    at_decide("work-a")
    keys_sender.reply = keys
    reads = record.reads
    response = read()
    assert (response.status_code, response.json()) == (503, COULDNT_CHECK)
    assert record.reads == reads
