"""Rule 25, the deploy ask's part: each ask reaches only its own path.

A deploy is one POST to the deploy path on the caller's host, and the permit it gives the guard
allows that and nothing else. The token ask still sends only to its own path.
"""

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH, deploy_permit_for
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD


def test_rule_25_each_deploy_is_one_post_to_the_deploy_path_on_its_host(deploy, landlord):
    deploy()
    deploy("client-b-app")
    assert [(sent.method, sent.host, sent.path) for sent in landlord.sent] == [
        ("POST", HOST, DEPLOY_PATH),
        ("POST", HOST, DEPLOY_PATH),
    ]
    assert all(sent.url == f"{THE_LANDLORD.origin}{DEPLOY_PATH}" for sent in landlord.sent)


def test_rule_25_each_ask_gives_the_guard_a_permit_for_its_own_path_alone(
    ask, deploy, landlord, landlord_outbound
):
    deploy()
    ask()
    deploy()
    assert [sent.path for sent in landlord.sent] == [DEPLOY_PATH, GITHUB_TOKEN_PATH, DEPLOY_PATH]
    first_deploy, token, second_deploy = landlord_outbound.permits
    for permit in (first_deploy, second_deploy):
        assert permit("POST", HOST, DEPLOY_PATH) is True
        assert permit("POST", HOST, GITHUB_TOKEN_PATH) is False
    assert token("POST", HOST, GITHUB_TOKEN_PATH) is True
    assert token("POST", HOST, DEPLOY_PATH) is False


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("GET", HOST, DEPLOY_PATH),
        ("PUT", HOST, DEPLOY_PATH),
        ("DELETE", HOST, DEPLOY_PATH),
        ("POST", "another.example.test", DEPLOY_PATH),
        ("POST", f"sub.{HOST}", DEPLOY_PATH),
        ("POST", HOST, f"{DEPLOY_PATH}/"),
        ("POST", HOST, f"{DEPLOY_PATH}-all"),
        ("POST", HOST, GITHUB_TOKEN_PATH),
        ("POST", HOST, "/"),
    ],
)
def test_rule_25_the_deploy_permit_refuses_anything_else(
    deploy, landlord_outbound, method, host, path
):
    deploy()
    [permit] = landlord_outbound.permits
    assert permit(method, host, path) is False
    assert deploy_permit_for(HOST)(method, host, path) is False
