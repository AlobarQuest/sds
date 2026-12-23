"""Rule 25, the launch asks' part: each ask reaches only its own path, and a remove names the
launch it removes before it's sent.

A start is one POST to the start path on the caller's host, and a remove one POST to the remove
path; the permit each gives the guard allows that and nothing else. The token, deploy, and set
permits refuse both launch paths, and each launch permit refuses every other ask's path.
"""

import json

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH, permit_for
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH, deploy_permit_for
from sds.identity_and_secrets.landlord_launch import (
    REMOVE_PATH,
    START_PATH,
    remove_permit_for,
    start_permit_for,
)
from sds.identity_and_secrets.landlord_set import SET_PATH, set_permit_for
from sds.identity_and_secrets.launch_call import remove_ask
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH

OTHER_PATHS = [GITHUB_TOKEN_PATH, DEPLOY_PATH, SET_PATH]
LAUNCH_PERMITS = [(start_permit_for, START_PATH), (remove_permit_for, REMOVE_PATH)]
NEAR = [
    ("GET", HOST, "{path}"),
    ("PUT", HOST, "{path}"),
    ("DELETE", HOST, "{path}"),
    ("POST", "another.example.test", "{path}"),
    ("POST", f"sub.{HOST}", "{path}"),
    ("POST", HOST, "{path}/"),
    ("POST", HOST, "{path}s"),
    ("POST", HOST, "/v1/launch"),
    ("POST", HOST, "/v1/launch/run"),
    ("POST", HOST, "/"),
]


def test_rule_25_each_ask_is_one_post_to_its_own_path_on_its_host(start, remove, landlord):
    start()
    remove()
    assert [(sent.method, sent.host, sent.path) for sent in landlord.sent] == [
        ("POST", HOST, START_PATH),
        ("POST", HOST, REMOVE_PATH),
    ]
    assert [sent.url for sent in landlord.sent] == [
        f"{THE_LANDLORD.origin}{START_PATH}",
        f"{THE_LANDLORD.origin}{REMOVE_PATH}",
    ]


def test_rule_25_each_ask_gives_the_guard_a_permit_for_its_own_path_alone(
    ask, deploy, start, remove, landlord_outbound
):
    start()
    ask()
    remove()
    deploy()
    started, token, removed, deployed = landlord_outbound.permits
    assert started("POST", HOST, START_PATH) is True
    assert removed("POST", HOST, REMOVE_PATH) is True
    assert started("POST", HOST, REMOVE_PATH) is False
    assert removed("POST", HOST, START_PATH) is False
    for permit in (started, removed):
        assert all(permit("POST", HOST, path) is False for path in OTHER_PATHS)
    for permit in (token, deployed):
        assert permit("POST", HOST, START_PATH) is False
        assert permit("POST", HOST, REMOVE_PATH) is False


@pytest.mark.parametrize("path", [START_PATH, REMOVE_PATH])
@pytest.mark.parametrize("permit_of", [permit_for, deploy_permit_for, set_permit_for])
def test_rule_25_the_token_deploy_and_set_permits_refuse_both_launch_paths(permit_of, path):
    assert permit_of(HOST)("POST", HOST, path) is False


@pytest.mark.parametrize(("permit_of", "path"), LAUNCH_PERMITS)
@pytest.mark.parametrize(("method", "host", "shape"), NEAR)
def test_rule_25_each_launch_permit_refuses_anything_else(permit_of, path, method, host, shape):
    assert permit_of(HOST)(method, host, shape.format(path=path)) is False


@pytest.mark.parametrize(("permit_of", "path"), LAUNCH_PERMITS)
@pytest.mark.parametrize("other", [*OTHER_PATHS, START_PATH, REMOVE_PATH])
def test_rule_25_each_launch_permit_refuses_every_other_asks_path(permit_of, path, other):
    assert permit_of(HOST)("POST", HOST, other) is (other == path)


def test_rule_25_a_remove_names_the_launch_it_removes_before_its_sent(started, remove, landlord):
    remove()
    assert landlord.sent[-1].json == {"launch": LAUNCH}
    assert json.loads(remove_ask(LAUNCH)) == {"launch": LAUNCH}
