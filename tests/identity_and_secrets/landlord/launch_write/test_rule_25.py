"""Rule 25, the write ask's part: the ask reaches only its own path, and names the launch and step
it writes, and every path it writes or removes, before it's sent.

A write is one POST to the write path on the caller's host; the permit it gives the guard allows
that and nothing else. Every other ask's permit refuses the write path, and the write permit refuses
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
from sds.identity_and_secrets.landlord_launch_write import WRITE_PATH, write_permit_for
from sds.identity_and_secrets.landlord_set import SET_PATH, set_permit_for
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch_write.conftest import EVERY_KIND, STEP

OTHER_PATHS = [
    GITHUB_TOKEN_PATH,
    DEPLOY_PATH,
    SET_PATH,
    START_PATH,
    REMOVE_PATH,
    RUN_PATH,
    CLOSE_PATH,
    READ_PATH,
]
OTHER_PERMITS = [
    permit_for,
    deploy_permit_for,
    set_permit_for,
    start_permit_for,
    remove_permit_for,
    run_permit_for,
    close_permit_for,
    read_permit_for,
]
NEAR = [
    ("GET", HOST, WRITE_PATH),
    ("PUT", HOST, WRITE_PATH),
    ("DELETE", HOST, WRITE_PATH),
    ("POST", "another.example.test", WRITE_PATH),
    ("POST", f"sub.{HOST}", WRITE_PATH),
    ("POST", HOST, f"{WRITE_PATH}/"),
    ("POST", HOST, f"{WRITE_PATH}s"),
    ("POST", HOST, "/v1/launch"),
    ("POST", HOST, "/"),
]


@pytest.mark.usefixtures("launched")
def test_rule_25_a_write_is_one_post_to_its_own_path_naming_what_it_writes(write, landlord):
    sent = len(landlord.sent)
    write()
    [asked] = landlord.sent[sent:]
    assert (asked.method, asked.url) == ("POST", f"{THE_LANDLORD.origin}{WRITE_PATH}")
    assert (asked.json["launch"], asked.json["step"]) == (LAUNCH, STEP)
    assert [each["path"] for each in asked.json["files"]] == [each.path for each in EVERY_KIND]


@pytest.mark.usefixtures("launched")
def test_rule_25_a_write_gives_the_guard_a_permit_for_its_own_path_alone(write, landlord_outbound):
    write()
    permit = landlord_outbound.permits[-1]
    assert permit("POST", HOST, WRITE_PATH) is True
    assert all(permit("POST", HOST, path) is False for path in OTHER_PATHS)


@pytest.mark.parametrize("permit_of", OTHER_PERMITS)
def test_rule_25_every_other_permit_refuses_the_write_path(permit_of):
    assert permit_of(HOST)("POST", HOST, WRITE_PATH) is False


@pytest.mark.parametrize("path", OTHER_PATHS)
def test_rule_25_the_write_permit_refuses_every_other_asks_path(path):
    assert write_permit_for(HOST)("POST", HOST, path) is False


@pytest.mark.parametrize(("method", "host", "path"), NEAR)
def test_rule_25_the_write_permit_refuses_anything_else(method, host, path):
    assert write_permit_for(HOST)(method, host, path) is False
