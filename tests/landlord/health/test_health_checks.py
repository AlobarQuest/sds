"""The checks of what the landlord runs on: Docker and Coolify reply now, the reaper finishes its
passes, and Docker's storage has room. Each changes only the health answer: no ask is refused for
one."""

import threading
from functools import partial

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.docker_ping import ping
from sds.landlord.health_checks import Asked, Reaped, free_disk
from sds.landlord.launch_network import probe_on_schedule
from sds.landlord.reaper import reap_every
from sds.landlord.vendors import NothingMade, VendorFailed
from tests.landlord.conftest import log_lines
from tests.landlord.health.conftest import health_of


def _docker_gone(landlord):
    def gone():
        raise VendorFailed("Docker gave no answer: FileNotFoundError")

    landlord.launches.docker.subnets = gone
    landlord.served.checks.docker.ask_on_schedule()


def _coolify_gone(landlord):
    landlord.hosting.runs = None
    landlord.served.checks.coolify.ask_on_schedule()


def _reaper_stopped(landlord):
    landlord.launches.now.move(301)
    landlord.served.checks.docker.ask_on_schedule()
    landlord.served.checks.coolify.ask_on_schedule()
    landlord.served.moves.hold_on_schedule()
    landlord.served.proxy_off.take_off()


@pytest.mark.parametrize(
    ("gone", "named"),
    [
        (_docker_gone, "docker_replies"),
        (_coolify_gone, "coolify_replies"),
        (_reaper_stopped, "reaper"),
    ],
)
def test_one_that_fails_is_named_and_no_ask_is_refused_for_it(checked, gone, named):
    probe_on_schedule(checked.launches)
    assert health_of(checked)[0] == 200
    gone(checked)
    status, given = health_of(checked)
    assert (status, given["status"]) == (503, "not ready")
    assert [name for name, answer in given.items() if answer == "failed"] == [named]
    assert "couldn't check" not in given.values()
    assert checked.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})[0] == 200


def test_an_answer_too_old_is_couldnt_check_and_no_ask_is_refused_for_it(checked):
    checked.launches.now.move(301)
    checked.served.checks.reaper.finished()
    given = health_of(checked)[1]
    assert (given["docker_replies"], given["coolify_replies"]) == ("couldn't check",) * 2
    assert checked.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})[0] == 200


def test_a_request_for_the_health_asks_no_vendor(landlord):
    for _ in range(3):
        given = health_of(landlord)[1]
    assert (given["coolify"], given["coolify_replies"]) == ("couldn't check",) * 2
    assert landlord.hosting.versions_read == 0


@pytest.mark.parametrize(
    ("raised", "answer"),
    [
        (VendorFailed("Coolify answered 500, not 200"), Answer.FAILED),
        (NothingMade("the token isn't there"), Answer.COULDNT_CHECK),
        (KeyError("made-up reply text"), Answer.COULDNT_CHECK),
    ],
)
def test_a_vendors_failure_is_failed_and_a_question_never_put_is_couldnt_check(
    raised, answer, capfd
):
    def ask():
        raise raised

    asked = Asked("a made-up check", ask, 300)
    asked.ask_on_schedule()
    assert asked.look().answer is answer
    [line] = log_lines(capfd.readouterr())
    assert line["answer"] == answer.value
    assert "made-up reply text" not in line["reason"]


def test_dockers_ping_is_its_ok_over_the_socket(docker_api, socket_path):
    docker_api.replies.append((200, b"OK"))
    ping(docker_api.path)
    assert docker_api.asked == [("GET", "/_ping", b"")]
    for reply in ((500, b"OK"), (200, b"OK, but more"), (200, b"")):
        docker_api.replies.append(reply)
        with pytest.raises(VendorFailed):
            ping(docker_api.path)


def test_with_docker_gone_its_ping_says_so_without_its_path(socket_path):
    asked = Asked("Docker's reply", partial(ping, socket_path), 300)
    asked.ask_on_schedule()
    found = asked.look()
    assert found.answer is Answer.FAILED
    assert socket_path not in found.reason


def test_before_the_reapers_first_pass_its_couldnt_check_until_its_time_is_up():
    at = [0.0]
    reaped = Reaped(300, lambda: at[0])
    assert reaped.look().answer is Answer.COULDNT_CHECK
    at[0] = 301.0
    assert reaped.look().answer is Answer.FAILED
    reaped.finished()
    assert reaped.look().answer is Answer.PASSED


@pytest.mark.parametrize("broken", [False, True])
def test_a_pass_of_the_reaper_counts_only_when_it_finished(landlord, broken):
    def fails(label):
        raise VendorFailed("Docker gave no answer: TimeoutError")

    if broken:
        landlord.launches.docker.containers = fails
    stop, finished = threading.Event(), []
    stop.set()
    reap_every(landlord.launches, landlord.hosting, stop, lambda: finished.append("finished"))
    assert finished == ([] if broken else ["finished"])


def test_the_free_disk_is_judged_by_the_limit_and_one_that_cant_be_read_is_couldnt_check(tmp_path):
    assert free_disk(tmp_path, 1).answer is Answer.PASSED
    low = free_disk(tmp_path, 10**9)
    assert low.answer is Answer.FAILED
    gone = free_disk(tmp_path / "gone", 1)
    assert gone.answer is Answer.COULDNT_CHECK
    assert str(tmp_path) not in low.reason + gone.reason
