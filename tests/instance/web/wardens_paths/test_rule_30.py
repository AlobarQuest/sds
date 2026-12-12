"""Rule 30, the Warden's path's part: what arrives is checked before it's used, in one order.
Change Manager's credential first, then the bearer token, then the body, as on the client's paths.

A credential that doesn't open the path gets 403, and neither the token nor the body is looked at. A
missing or non-bearer `Authorization` is refused as the login's, and the body isn't read. The
Warden's login checker checks the token before any field is.
"""

import secrets

import pytest

from sds.intake.keeping import REQUEST_TEXT_BYTES
from sds.orchestrator.entries import Lifted, Retried

# Far over anything the path keeps.
OVERSIZED = b"{" + b" " * (8 * REQUEST_TEXT_BYTES)
BODIES = {"not JSON": b"not json at all", "oversized": OVERSIZED}
LOGIN_REFUSED = {"taken": "refused", "refusal": "LOGIN_REFUSED"}


@pytest.fixture(params=["missing", "blank", "space around", "wrong"])
def bad_credential(request):
    return {
        "missing": None,
        "blank": "",
        "space around": " made-up-credential ",
        "wrong": f"made-up-wrong-credential-{secrets.token_hex(16)}",
    }[request.param]


@pytest.mark.parametrize("content", BODIES.values(), ids=BODIES.keys())
def test_rule_30_a_credential_that_doesnt_open_gets_403_before_the_token_or_the_body(
    close, headers, watched, wardens_checker, body, bad_credential, content
):
    response = close(content=content, sent_headers=headers(credential=bad_credential))
    assert response.status_code == 403
    assert body(response)["code"] == "http_403"
    assert watched.reads == 0
    assert wardens_checker.asked == []


def test_rule_30_two_credential_headers_get_403_before_the_body(
    client, headers, credential_text, watched, wardens_checker
):
    sent = [*headers().items(), ("X-Change-Manager-Credential", credential_text)]
    response = client.post("/closes", content=b"{}", headers=sent)
    assert response.status_code == 403
    assert watched.reads == 0
    assert wardens_checker.asked == []


@pytest.mark.parametrize(
    "authorization",
    [None, "", "Bearer", "Bearer ", "Bearer  two-spaces", "Basic bWFkZS11cA==", "made-up-token"],
)
@pytest.mark.parametrize("content", BODIES.values(), ids=BODIES.keys())
def test_rule_30_no_one_bearer_token_is_refused_as_the_login_before_the_body(
    close, headers, watched, wardens_checker, authorization, content
):
    response = close(content=content, sent_headers=headers(authorization=authorization))
    assert (response.status_code, response.json()) == (400, LOGIN_REFUSED)
    assert watched.reads == 0
    assert wardens_checker.asked == []


def test_rule_30_two_authorization_headers_are_refused_as_the_login_before_the_body(
    client, headers, token, watched, wardens_checker
):
    sent = [*headers().items(), ("Authorization", f"Bearer {token.reveal()}")]
    response = client.post("/closes", content=b"{}", headers=sent)
    assert (response.status_code, response.json()) == (400, LOGIN_REFUSED)
    assert watched.reads == 0
    assert wardens_checker.asked == []


def test_rule_30_the_token_is_checked_once_and_before_the_body(close, wardens_checker, token):
    response = close(content=b"not json")
    assert response.json()["refusal"] == "NOT_A_REQUEST"
    assert wardens_checker.asked == [token]


@pytest.mark.parametrize("content", BODIES.values(), ids=BODIES.keys())
def test_rule_30_the_lift_route_checks_the_credential_before_the_token_or_the_body(
    lift, headers, watched, wardens_checker, bad_credential, content
):
    response = lift(content=content, sent_headers=headers(credential=bad_credential))
    assert response.status_code == 403
    assert watched.reads == 0
    assert wardens_checker.asked == []


def test_rule_30_the_lift_routes_token_is_checked_once_and_before_the_body(
    lift, wardens_checker, token
):
    response = lift(content=b"not json")
    assert response.json()["refusal"] == "NOT_A_REQUEST"
    assert wardens_checker.asked == [token]


def test_rule_30_a_lift_with_another_field_is_refused_and_adds_nothing(
    lift, flow, held_work, record
):
    response = lift({"work": flow.work, "round": 1, "commit": "made-up"})
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "NOT_A_REQUEST"},
    )
    assert [entry for entry in record.entries(flow.work) if type(entry) is Lifted] == []


@pytest.mark.parametrize(
    "body",
    [{}, {"round": None}, {"round": "1"}, {"round": 0}, {"round": -1}, {"round": 1.5}],
    ids=["missing", "null", "text", "zero", "negative", "not whole"],
)
def test_rule_30_a_retry_whose_round_isnt_a_whole_number_from_1_is_refused_and_adds_nothing(
    retry, flow, stuck_work, record, body
):
    response = retry({"work": flow.work, **body})
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "NOT_A_REQUEST"},
    )
    assert [entry for entry in record.entries(flow.work) if type(entry) is Retried] == []
