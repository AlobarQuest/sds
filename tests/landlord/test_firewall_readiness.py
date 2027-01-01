"""The firewall's probe on its schedule, and the landlord's readiness answer: what the last probe
found, a start's or the schedule's, with its age. One that's too old, or never ran, couldn't
check."""

import json
import threading

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.__main__ import landlord_from, schedules
from sds.landlord.launch_network import (
    CONNECTED,
    PROBE_EVERY_S,
    REFUSED,
    SCHEDULED,
    STALE_AFTER,
    probe_on_schedule,
)
from sds.landlord.schedule import every
from sds.landlord.settings import settings_from
from sds.landlord.vendors import VendorFailed
from tests.fakes.docker.conftest import FakeProxy
from tests.landlord.conftest import (
    FakeSender,
    check_all_but_the_firewall,
    log_lines,
    start_body,
    started,
)
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS
from tests.landlord.test_settings import GOOD

# What the health answer gives beside the firewall's.
OTHERS = {
    **dict.fromkeys(("list", "coolify", "docker_replies", "coolify_replies"), "passed"),
    **dict.fromkeys(("reaper", "disk"), "passed"),
    "heartbeat": "not set up",
    # No time is known for the made-up credentials, which changes no status.
    "credential_ages": "couldn't check",
    "state_backup": "no backup",
    "moves_held": "passed",
    # These clients have no landlord network, which changes no status.
    "proxy_off": "couldn't check",
    "apps_coolify_builds": 2,
}


@pytest.fixture(autouse=True)
def the_other_checks_passed(landlord):
    check_all_but_the_firewall(landlord.served)


def ready(landlord):
    status, body = landlord.ask("/health/ready", None, method="GET", credential="")
    return status, json.loads(body)


def test_before_the_first_probe_it_isnt_ready(landlord):
    given = OTHERS | {"status": "not ready", "firewall": "couldn't check", "age_s": None}
    assert ready(landlord) == (503, given)


def test_a_probe_that_passes_is_ready_with_its_age_and_leaves_nothing(landlord, docker):
    probe_on_schedule(landlord.launches)
    landlord.launches.now.move(42)
    given = OTHERS | {"status": "ready", "firewall": "passed", "age_s": 42}
    assert ready(landlord) == (200, given)
    assert (docker.containers_, docker.networks_) == ({}, {})


@pytest.mark.parametrize(
    ("probe", "control", "answer"),
    [(REFUSED + 2, CONNECTED, "failed"), (1, CONNECTED, "couldn't check")]
    + [(REFUSED, REFUSED + 5, "couldn't check")],
)
def test_a_probe_that_doesnt_pass_isnt_ready_and_is_logged(
    landlord, docker, capfd, probe, control, answer
):
    docker.probe_exit, docker.control_exit = probe, control
    probe_on_schedule(landlord.launches)
    [line] = log_lines(capfd.readouterr())
    assert line["passed"] is False and line["reason"]
    status, given = ready(landlord)
    assert (status, given["status"], given["firewall"]) == (503, "not ready", answer)
    assert "reason" not in given
    assert (docker.containers_, docker.networks_) == ({}, {})


@pytest.mark.parametrize("failing", ["create_network", "remove_network", "remove_container"])
def test_docker_failing_after_a_pass_is_couldnt_check_not_the_last_pass(landlord, docker, failing):
    probe_on_schedule(landlord.launches)
    docker.failing = {failing}
    probe_on_schedule(landlord.launches)
    assert ready(landlord)[1]["firewall"] == "couldn't check"
    docker.failing = set()
    probe_on_schedule(landlord.launches)
    assert ready(landlord)[0] == 200


def test_a_range_with_no_subnet_free_says_nothing_of_the_firewall(landlord, docker):
    probe_on_schedule(landlord.launches)
    docker.networks_["taken"] = ("10.240.0.0/16", {})
    assert landlord.ask(START_PATH, start_body())[0] == 503
    assert ready(landlord)[0] == 200


def test_a_result_too_old_is_couldnt_check(landlord):
    probe_on_schedule(landlord.launches)
    landlord.launches.now.move(STALE_AFTER.total_seconds() + 1)
    status, given = ready(landlord)
    assert (status, given["firewall"]) == (503, "couldn't check")
    assert given["age_s"] > PROBE_EVERY_S


def test_what_a_stopped_landlord_left_of_a_probe_is_removed_first(landlord, docker):
    docker.networks_[SCHEDULED] = ("10.240.0.0/28", {})
    probe_on_schedule(landlord.launches)
    assert ready(landlord)[0] == 200


def test_a_starts_own_probe_is_the_last_result_too(landlord, docker):
    probe_on_schedule(landlord.launches)
    docker.probe_exit = CONNECTED
    assert landlord.ask(START_PATH, start_body())[0] == 503
    assert ready(landlord)[1]["firewall"] == "failed"


def test_a_landlord_schedules_the_reaper_the_probe_the_proxy_and_coolifys_version(
    landlord, docker, tmp_path
):
    token = tmp_path / "coolify-token"
    token.write_text("made-up-coolify-token")
    token.chmod(0o400)
    given = GOOD | {
        "SDS_LANDLORD_CLIENTS": str(landlord.paths["clients"]),
        "SDS_LANDLORD_STATE": str(tmp_path / "state"),
        "SDS_LANDLORD_COOLIFY_TOKEN_FILE": str(token),
    }
    settings = settings_from(given)
    landlord.paths["clients"].write_text(HOSTED_LIST)
    docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
    docker.others[settings.proxy] = FakeProxy({})
    launch = started(landlord, time_limit_s=60)
    landlord.launches.now.move(61)
    stop = threading.Event()
    # Each runs one pass, and stops.
    stop.set()
    served = landlord_from(settings, FakeSender(Reply(200, b"4.7.13")), docker)
    served.launches.now = landlord.launches.now
    served.launches.journal = landlord.launches.journal
    for schedule in schedules(settings, served, stop):
        schedule()
    assert launch not in docker.containers_
    assert served.launches.probed is not None
    assert served.coolifys_version.look().answer is Answer.PASSED
    assert set(docker.others[settings.proxy].addresses) == set(SUBNETS)


def test_a_pass_that_fails_is_logged_and_the_next_runs(capfd):
    stop, ran = threading.Event(), []

    def fails():
        ran.append("fails")
        if len(ran) > 2:
            stop.set()
        raise VendorFailed("made-up reason") if len(ran) == 1 else RuntimeError("made-up text")

    every(0.001, stop, "a made-up pass failed", fails, lambda: ran.append("next"))
    assert ran == ["fails", "next", "fails", "next"]
    first, second = log_lines(capfd.readouterr())
    assert (first["event"], first["reason"]) == ("a made-up pass failed", "made-up reason")
    assert second["error"] == "RuntimeError"
    assert "made-up text" not in json.dumps(second)
