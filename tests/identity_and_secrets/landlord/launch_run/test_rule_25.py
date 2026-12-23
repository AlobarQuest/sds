"""Rule 25, the run and close asks' part: each ask reaches only its own path, and names the launch
it acts in before it's sent.

A run is one POST to the run path on the caller's host, and a close one POST to the close path; the
permit each gives the guard allows that and nothing else. The token, deploy, set, start, and remove
permits refuse both new paths, and each new permit refuses every other ask's path.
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
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    RUN_PATH,
    close_permit_for,
    run_permit_for,
)
from sds.identity_and_secrets.landlord_set import SET_PATH, set_permit_for
from sds.identity_and_secrets.launch_run_call import close_ask, run_ask
from tests.identity_and_secrets.landlord.conftest import HOST, THE_LANDLORD
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch_run.conftest import RUN, RUN_ASKED

OTHER_PATHS = [GITHUB_TOKEN_PATH, DEPLOY_PATH, SET_PATH, START_PATH, REMOVE_PATH]
OTHER_PERMITS = [permit_for, deploy_permit_for, set_permit_for, start_permit_for, remove_permit_for]
NEW_PERMITS = [(run_permit_for, RUN_PATH), (close_permit_for, CLOSE_PATH)]
NEAR = [
    ("GET", HOST, "{path}"),
    ("PUT", HOST, "{path}"),
    ("DELETE", HOST, "{path}"),
    ("POST", "another.example.test", "{path}"),
    ("POST", f"sub.{HOST}", "{path}"),
    ("POST", HOST, "{path}/"),
    ("POST", HOST, "{path}s"),
    ("POST", HOST, "/v1/launch"),
    ("POST", HOST, "/v1/launch/open-network"),
    ("POST", HOST, "/v1/launch/read"),
    ("POST", HOST, "/"),
]


@pytest.mark.usefixtures("launched")
def test_rule_25_each_ask_is_one_post_to_its_own_path_on_its_host(run, close, landlord):
    run()
    close()
    assert [(sent.method, sent.host, sent.path) for sent in landlord.sent[-2:]] == [
        ("POST", HOST, RUN_PATH),
        ("POST", HOST, CLOSE_PATH),
    ]
    assert [sent.url for sent in landlord.sent[-2:]] == [
        f"{THE_LANDLORD.origin}{RUN_PATH}",
        f"{THE_LANDLORD.origin}{CLOSE_PATH}",
    ]


@pytest.mark.usefixtures("launched")
def test_rule_25_each_ask_gives_the_guard_a_permit_for_its_own_path_alone(
    run, close, landlord_outbound
):
    run()
    close()
    ran, closed = landlord_outbound.permits[-2:]
    assert ran("POST", HOST, RUN_PATH) is True
    assert closed("POST", HOST, CLOSE_PATH) is True
    assert ran("POST", HOST, CLOSE_PATH) is False
    assert closed("POST", HOST, RUN_PATH) is False
    for permit in (ran, closed):
        assert all(permit("POST", HOST, path) is False for path in OTHER_PATHS)


@pytest.mark.parametrize("path", [RUN_PATH, CLOSE_PATH])
@pytest.mark.parametrize("permit_of", OTHER_PERMITS)
def test_rule_25_every_other_permit_refuses_both_new_paths(permit_of, path):
    assert permit_of(HOST)("POST", HOST, path) is False


@pytest.mark.parametrize(("permit_of", "path"), NEW_PERMITS)
@pytest.mark.parametrize(("method", "host", "shape"), NEAR)
def test_rule_25_each_new_permit_refuses_anything_else(permit_of, path, method, host, shape):
    assert permit_of(HOST)(method, host, shape.format(path=path)) is False


@pytest.mark.parametrize(("permit_of", "path"), NEW_PERMITS)
@pytest.mark.parametrize("other", [*OTHER_PATHS, RUN_PATH, CLOSE_PATH])
def test_rule_25_each_new_permit_refuses_every_other_asks_path(permit_of, path, other):
    assert permit_of(HOST)("POST", HOST, other) is (other == path)


@pytest.mark.usefixtures("launched")
def test_rule_25_a_run_and_a_close_name_the_launch_they_act_in_before_theyre_sent(
    run, close, landlord
):
    run()
    close()
    assert landlord.sent[-2].json == RUN
    assert landlord.sent[-1].json == {"launch": LAUNCH}
    assert json.loads(run_ask(RUN_ASKED)) == RUN
    assert json.loads(close_ask(LAUNCH)) == {"launch": LAUNCH}
