"""Rule 25, the landlord caller's part: it sends to nothing but the one path on its host.

Each ask is one POST to the contract's path on the host the caller was built with; its permit
allows that and nothing else.
"""

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH, permit_for
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD


def test_rule_25_each_ask_is_one_post_to_the_one_path_on_its_host(ask, landlord):
    ask()
    ask("client-b-app")
    assert [(sent.method, sent.host, sent.path) for sent in landlord.sent] == [
        ("POST", HOST, GITHUB_TOKEN_PATH),
        ("POST", HOST, GITHUB_TOKEN_PATH),
    ]
    assert all(sent.url == f"{THE_LANDLORD.origin}{GITHUB_TOKEN_PATH}" for sent in landlord.sent)


def test_rule_25_the_permit_given_the_guard_allows_the_one_path(ask, landlord_outbound):
    ask()
    [permit] = landlord_outbound.permits
    assert permit("POST", HOST, GITHUB_TOKEN_PATH) is True


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("GET", HOST, GITHUB_TOKEN_PATH),
        ("PUT", HOST, GITHUB_TOKEN_PATH),
        ("DELETE", HOST, GITHUB_TOKEN_PATH),
        ("POST", "another.example.test", GITHUB_TOKEN_PATH),
        ("POST", f"sub.{HOST}", GITHUB_TOKEN_PATH),
        ("POST", HOST, f"{GITHUB_TOKEN_PATH}/"),
        ("POST", HOST, "/v1/deploy"),
        ("POST", HOST, "/v1/set-variable"),
        ("POST", HOST, "/v1/github-token-for-all"),
        ("POST", HOST, "/"),
    ],
)
def test_rule_25_the_permit_refuses_anything_else(ask, landlord_outbound, method, host, path):
    ask()
    [permit] = landlord_outbound.permits
    assert permit(method, host, path) is False
    assert permit_for(HOST)(method, host, path) is False
