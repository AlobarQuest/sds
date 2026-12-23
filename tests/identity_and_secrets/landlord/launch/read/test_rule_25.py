"""Rule 25, the read-out ask's part: the ask reaches only its own path, and names the launch it
reads before it's sent.

A read is one POST to the read path on the caller's host; the permit it gives the guard allows that
and nothing else. Every other ask's permit refuses the read path, and the read permit refuses
theirs.
"""

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH, permit_for
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH, deploy_permit_for
from sds.identity_and_secrets.landlord_launch import (
    REMOVE_PATH,
    START_PATH,
    remove_permit_for,
    start_permit_for,
)
from sds.identity_and_secrets.landlord_launch_read import READ_PATH, read_permit_for
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    RUN_PATH,
    close_permit_for,
    run_permit_for,
)
from sds.identity_and_secrets.landlord_set import SET_PATH, set_permit_for
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH

OTHER_PATHS = [
    GITHUB_TOKEN_PATH,
    DEPLOY_PATH,
    SET_PATH,
    START_PATH,
    REMOVE_PATH,
    RUN_PATH,
    CLOSE_PATH,
]
OTHER_PERMITS = [
    permit_for,
    deploy_permit_for,
    set_permit_for,
    start_permit_for,
    remove_permit_for,
    run_permit_for,
    close_permit_for,
]
NEAR = [
    ("GET", HOST, READ_PATH),
    ("PUT", HOST, READ_PATH),
    ("DELETE", HOST, READ_PATH),
    ("POST", "another.example.test", READ_PATH),
    ("POST", f"sub.{HOST}", READ_PATH),
    ("POST", HOST, f"{READ_PATH}/"),
    ("POST", HOST, f"{READ_PATH}s"),
    ("POST", HOST, "/v1/launch"),
    ("POST", HOST, "/v1/launch/write"),
    ("POST", HOST, "/"),
]


@pytest.mark.usefixtures("started")
def test_rule_25_a_read_is_one_post_to_its_own_path_naming_the_launch(read, landlord):
    sent = len(landlord.sent)
    read()
    [asked] = landlord.sent[sent:]
    assert (asked.method, asked.url) == ("POST", f"{THE_LANDLORD.origin}{READ_PATH}")
    assert asked.json == {"launch": LAUNCH}


@pytest.mark.usefixtures("started")
def test_rule_25_a_read_gives_the_guard_a_permit_for_its_own_path_alone(read, landlord_outbound):
    read()
    permit = landlord_outbound.permits[-1]
    assert permit("POST", HOST, READ_PATH) is True
    assert all(permit("POST", HOST, path) is False for path in OTHER_PATHS)


@pytest.mark.parametrize("permit_of", OTHER_PERMITS)
def test_rule_25_every_other_permit_refuses_the_read_path(permit_of):
    assert permit_of(HOST)("POST", HOST, READ_PATH) is False


@pytest.mark.parametrize("path", OTHER_PATHS)
def test_rule_25_the_read_permit_refuses_every_other_asks_path(path):
    assert read_permit_for(HOST)("POST", HOST, path) is False


@pytest.mark.parametrize(("method", "host", "path"), NEAR)
def test_rule_25_the_read_permit_refuses_anything_else(method, host, path):
    assert read_permit_for(HOST)(method, host, path) is False
