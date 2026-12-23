"""The landlord's heartbeat: success when every check passed, the failure signal when one failed,
and nothing when one couldn't check, when its address isn't placed, or once the landlord stops."""

import dataclasses
import threading
import time

import pytest

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.__main__ import landlord_from, schedules
from sds.landlord.approved_releases import RAW_HOST
from sds.landlord.settings import settings_from
from tests.fakes.docker.conftest import FakeProxy
from tests.landlord.conftest import log_lines
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS
from tests.landlord.health.conftest import TAKEN, health_of, place_address
from tests.landlord.test_settings import GOOD

PASSED = Result("made up", Answer.PASSED)
FAILED = Result("made up", Answer.FAILED, "a made-up reason")
COULDNT_CHECK = Result("made up", Answer.COULDNT_CHECK, "a made-up reason")


def test_it_says_success_or_failure_and_nothing_when_a_check_couldnt_check(
    heartbeat, address, capfd
):
    beating, sender = heartbeat(TAKEN, TAKEN)
    for health in (PASSED, FAILED, COULDNT_CHECK):
        beating.beat(health)
    sent = [(each.method, each.url, each.body) for each in sender.sent]
    assert sent == [("GET", address, b""), ("GET", f"{address}/fail", b"")]
    failed, silent = log_lines(capfd.readouterr())
    assert (failed["reason"], silent["reason"]) == ("a made-up reason",) * 2


def test_a_body_is_posted_and_a_beat_says_whether_it_was_taken(heartbeat, address):
    beating, sender = heartbeat(TAKEN, Reply(200, b"OK (not found)"))
    assert beating.beat(FAILED, "made up: \u2713") is True
    assert beating.beat(PASSED, "made up") is False
    assert beating.beat(COULDNT_CHECK, "made up") is False
    sent = [(each.method, each.url, each.body.decode()) for each in sender.sent]
    assert sent == [("POST", f"{address}/fail", "made up: \u2713"), ("POST", address, "made up")]


def test_with_no_address_placed_nothing_is_sent_and_the_log_says_so_once(
    heartbeat, landlord, capfd
):
    beating, sender = heartbeat(placed=None)
    for _ in range(3):
        beating.beat(PASSED)
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["answer"]) == ("no heartbeat is sent: its address", "not set up")
    assert sender.sent == []
    assert health_of(landlord)[1]["heartbeat"] == "not set up"


def test_an_address_placed_later_is_used_at_the_next_beat_with_no_restart(landlord, address):
    assert health_of(landlord)[1]["heartbeat"] == "not set up"
    place_address(landlord.paths["heartbeat"], address)
    assert health_of(landlord)[1]["heartbeat"] == "set up"


@pytest.mark.parametrize(
    ("placed", "why"),
    [
        ("http://healthchecks.example.test/ping/made-up", "https address"),
        ("https://healthchecks.example.test", "https address"),
        ("https://healthchecks.example.test/ping/made-up/", "https address"),
        ("https://healthchecks.example.test/ping/../made-up", "https address"),
        ("https://healthchecks.example.test/ping/made-up?rid=1", "https address"),
        ("https://healthchecks.example.test:8000/ping/made-up", "https address"),
        ("https://healthchecks.example.test/ping/made-up\n", "space around"),
    ],
)
def test_what_isnt_an_address_is_couldnt_check_and_the_log_says_why(heartbeat, placed, why, capfd):
    beating, sender = heartbeat(placed=placed)
    beating.beat(PASSED)
    assert beating.set_up().value == "couldn't check"
    assert sender.sent == []
    [line] = log_lines(capfd.readouterr())
    assert line["answer"] == "couldn't check" and why in line["reason"]


class Outside:
    """Coolify, GitHub, which has no list of approved releases, and Healthchecks, each answering by
    its host; `beats` holds each heartbeat's path."""

    def __init__(self):
        self.beats = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        if url == f"https://{GOOD['SDS_LANDLORD_COOLIFY_HOST']}/api/v1/version":
            return Reply(200, b"4.7.13")
        if url.startswith(f"https://{RAW_HOST}/"):
            return Reply(404, b"")
        self.beats.append(url)
        return TAKEN


@pytest.fixture
def started(landlord, docker, docker_api, tmp_path, address):
    """The landlord as its start builds it, all it runs on answering, and its settings."""
    for name in ("coolify-token", "heartbeat-file"):
        place_address(tmp_path / name, address if name == "heartbeat-file" else "made-up-token")
    settings = settings_from(
        GOOD
        | {
            "SDS_LANDLORD_CLIENTS": str(landlord.paths["clients"]),
            "SDS_LANDLORD_STATE": str(tmp_path / "state"),
            "SDS_LANDLORD_COOLIFY_TOKEN_FILE": str(tmp_path / "coolify-token"),
            "SDS_LANDLORD_HEARTBEAT_FILE": str(tmp_path / "heartbeat-file"),
            "SDS_LANDLORD_DOCKER_SOCKET": docker_api.path,
        }
    )
    # The test's own disk may be nearly full.
    settings = dataclasses.replace(settings, disk_free_mib=1)
    landlord.paths["clients"].write_text(HOSTED_LIST)
    docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
    docker.others[settings.proxy] = FakeProxy({})
    outside = Outside()
    return settings, landlord_from(settings, outside, docker), outside


def test_its_schedules_check_everything_and_send_success_and_a_failure_once_docker_is_gone(
    started, docker_api, address
):
    settings, served, outside = started
    stop = threading.Event()
    # Each runs one pass, the heartbeat's last.
    stop.set()
    docker_api.replies.append((200, b"OK"))
    for schedule in schedules(settings, served, stop):
        schedule()
    docker_api.replies.append((500, b""))
    for schedule in schedules(settings, served, stop):
        schedule()
    assert outside.beats == [address, f"{address}/fail"]


def test_a_stopped_landlord_sends_no_more_heartbeats(started, docker_api):
    settings, served, outside = started
    stop, once = threading.Event(), threading.Event()
    once.set()
    docker_api.replies.append((200, b"OK"))
    for schedule in schedules(settings, served, once)[:-1]:
        schedule()
    often = dataclasses.replace(settings, heartbeat_seconds=0.01)
    beating = threading.Thread(target=schedules(often, served, stop)[-1])
    beating.start()
    try:
        end = time.monotonic() + 10
        while len(outside.beats) < 3 and time.monotonic() < end:
            time.sleep(0.01)
    finally:
        stop.set()
        beating.join(10)
    assert not beating.is_alive()
    sent = len(outside.beats)
    assert sent >= 3
    time.sleep(0.1)
    assert len(outside.beats) == sent
