"""The health's part of the proxy on a client's landlord network: failed while it's there, couldn't
check when that can't be known, and passed only once every listed client's network was looked at.
The landlord stays ready for its asks, and the heartbeat carries it."""

import threading

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord import readiness
from sds.landlord.__main__ import landlord_from, schedules
from sds.landlord.launch_network import probe_on_schedule
from sds.landlord.settings import settings_from
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import LANDLORD_NETWORKS, PROXY, FakeSender, add_landlord_networks
from tests.landlord.health.conftest import health_of
from tests.landlord.test_settings import GOOD

A = next(iter(LANDLORD_NETWORKS))


def put_on(docker, network=A):
    docker.others[PROXY].addresses[network] = "10.240.249.4"


def answer_in_both(landlord):
    """The health answer's, once it's the heartbeat's too; the landlord is ready all the while."""
    status, given = health_of(landlord)
    assert (status, given["status"]) == (200, "ready")
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})[0] == 200
    assert readiness.health_of(landlord.served).answer.value == given["proxy_off"]
    return given["proxy_off"]


def test_while_it_cant_be_taken_off_its_failed_and_once_its_off_its_passed(checked):
    docker = checked.launches.docker
    probe_on_schedule(checked.launches)
    assert answer_in_both(checked) == "passed"
    put_on(docker)
    docker.failing = {"disconnect"}
    checked.served.proxy_off.take_off()
    assert answer_in_both(checked) == "failed"
    docker.failing = set()
    checked.served.proxy_off.take_off()
    assert answer_in_both(checked) == "passed"


def _no_network(landlord):
    del landlord.launches.docker.networks_[A]


def _no_proxy(landlord):
    del landlord.launches.docker.others[PROXY]


def _a_proxy_with_no_networks(landlord):
    landlord.launches.docker.others[PROXY].addresses = {}


def _no_reply(landlord):
    def fails(label):
        raise VendorFailed("Docker answered 500 to GET /networks")

    landlord.launches.docker.networks = fails


def _no_list(landlord):
    landlord.paths["clients"].write_text("not a list")
    (landlord.paths["clients"].parent / "state" / "last-good-clients.toml").unlink()


@pytest.mark.parametrize(
    "gone", [_no_network, _no_proxy, _a_proxy_with_no_networks, _no_reply, _no_list]
)
def test_what_cant_be_read_is_couldnt_check(checked, gone):
    gone(checked)
    checked.served.proxy_off.take_off()
    found = checked.served.proxy_off.look()
    assert found.answer is Answer.COULDNT_CHECK
    assert found.reason


def test_before_the_first_pass_its_couldnt_check_and_a_pass_that_stopped_is_failed(landlord):
    add_landlord_networks(landlord.launches.docker)
    proxy_off = landlord.served.proxy_off
    assert proxy_off.look().answer is Answer.COULDNT_CHECK
    proxy_off.take_off()
    assert proxy_off.look().answer is Answer.PASSED
    landlord.launches.now.move(301)
    assert proxy_off.look().answer is Answer.FAILED


def test_one_of_the_landlords_schedules_takes_it_off(landlord, tmp_path):
    docker = landlord.launches.docker
    add_landlord_networks(docker)
    settings = settings_from(
        GOOD
        | {
            "SDS_LANDLORD_CLIENTS": str(landlord.paths["clients"]),
            "SDS_LANDLORD_STATE": str(tmp_path / "state"),
            "SDS_LANDLORD_PROXY": PROXY,
        }
    )
    served = landlord_from(settings, FakeSender(), docker)
    put_on(docker)
    stop = threading.Event()
    # The schedule runs one pass.
    stop.set()
    [takes_off] = [
        each for each in schedules(settings, served, stop) if served.proxy_off.take_off in each.args
    ]
    takes_off()
    assert A not in docker.others[PROXY].addresses
    assert served.proxy_off.look().answer is Answer.PASSED
