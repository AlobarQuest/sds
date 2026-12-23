"""Rule 25, the set ask's part: each ask reaches only its own path.

A set is one POST to the set path on the caller's host, and the permit it gives the guard allows
that and nothing else. The token and deploy asks still send only to their own paths, and their
permits refuse the set path.
"""

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH, permit_for
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH, deploy_permit_for
from sds.identity_and_secrets.landlord_set import SET_PATH, set_permit_for
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD


def test_rule_25_each_set_is_one_post_to_the_set_path_on_its_host(set_variable, landlord):
    set_variable()
    set_variable("client-b-app")
    assert [(sent.method, sent.host, sent.path) for sent in landlord.sent] == [
        ("POST", HOST, SET_PATH),
        ("POST", HOST, SET_PATH),
    ]
    assert all(sent.url == f"{THE_LANDLORD.origin}{SET_PATH}" for sent in landlord.sent)


def test_rule_25_each_ask_gives_the_guard_a_permit_for_its_own_path_alone(
    ask, deploy, set_variable, landlord, landlord_outbound
):
    set_variable()
    ask()
    deploy()
    set_variable()
    assert [sent.path for sent in landlord.sent] == [
        SET_PATH,
        GITHUB_TOKEN_PATH,
        DEPLOY_PATH,
        SET_PATH,
    ]
    first_set, token, started, second_set = landlord_outbound.permits
    for permit in (first_set, second_set):
        assert permit("POST", HOST, SET_PATH) is True
        assert permit("POST", HOST, GITHUB_TOKEN_PATH) is False
        assert permit("POST", HOST, DEPLOY_PATH) is False
    assert token("POST", HOST, GITHUB_TOKEN_PATH) is True
    assert started("POST", HOST, DEPLOY_PATH) is True
    for permit in (token, started):
        assert permit("POST", HOST, SET_PATH) is False


def test_rule_25_the_token_and_deploy_permits_refuse_the_set_path():
    assert permit_for(HOST)("POST", HOST, SET_PATH) is False
    assert deploy_permit_for(HOST)("POST", HOST, SET_PATH) is False


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("GET", HOST, SET_PATH),
        ("PUT", HOST, SET_PATH),
        ("PATCH", HOST, SET_PATH),
        ("DELETE", HOST, SET_PATH),
        ("POST", "another.example.test", SET_PATH),
        ("POST", f"sub.{HOST}", SET_PATH),
        ("POST", HOST, f"{SET_PATH}/"),
        ("POST", HOST, f"{SET_PATH}s"),
        ("POST", HOST, "/v1/set-secret"),
        ("POST", HOST, GITHUB_TOKEN_PATH),
        ("POST", HOST, DEPLOY_PATH),
        ("POST", HOST, "/"),
    ],
)
def test_rule_25_the_set_permit_refuses_anything_else(
    set_variable, landlord_outbound, method, host, path
):
    set_variable()
    [permit] = landlord_outbound.permits
    assert permit(method, host, path) is False
    assert set_permit_for(HOST)(method, host, path) is False
