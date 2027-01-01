"""Rule 21, for an app the landlord builds: the same deploy asked twice at once, again after its
caller stopped waiting, or again after the landlord restarted makes one build, and leaves nothing
behind."""

import threading
import time
from datetime import timedelta

import pytest

from sds.landlord.journal import Journal
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    EXPIRES_LABEL,
    KIND_APP_BUILD,
    LABEL,
)
from sds.landlord.reaper import reap
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, fake_launches


class HeldBuild:
    """Holds each build of the fake Docker's until it's let go."""

    def __init__(self, docker):
        self.build_image = docker.build_image
        self.begun, self.go = threading.Event(), threading.Event()
        self.builds = 0
        docker.build_image = self

    def __call__(self, *given, **limits):
        self.builds += 1
        self.begun.set()
        assert self.go.wait(10)
        self.build_image(*given, **limits)


class Asking:
    """An ask on a thread of its own, and its status once it's answered."""

    def __init__(self, ask):
        self.status = None
        self.thread = threading.Thread(target=self._run, args=(ask,))
        self.thread.start()

    def _run(self, ask):
        self.status = ask()

    def answered(self):
        self.thread.join(10)
        return self.status


def until(is_so):
    for _ in range(1000):
        if is_so():
            return
        time.sleep(0.01)
    raise AssertionError("it never came to be so")


def test_rule_21_two_same_asks_at_once_make_one_build(built):
    held = HeldBuild(built.docker)
    first = Asking(built.deploy)
    assert held.begun.wait(10)
    second = Asking(built.deploy)
    until(lambda: len(built.code.compared) == 2)
    # Time for the second to begin a build, were it not to wait its turn.
    time.sleep(0.3)
    assert held.builds == 1
    held.go.set()
    assert (first.answered(), second.answered()) == (202, 202)
    assert built.built == [COMMIT]
    assert [change[0] for change in built.hosting.changes] == ["name", "start"]
    assert built.left == [] and built.launches.migrating == {}


def test_rule_21_an_ask_after_its_caller_stopped_waiting_finds_the_build(built):
    held = HeldBuild(built.docker)
    # A caller that stops waiting ends its connection; the landlord's work on its ask goes on.
    given_up = Asking(built.deploy)
    assert held.begun.wait(10)
    held.go.set()
    given_up.answered()
    assert built.deploy() == 202
    assert built.built == [COMMIT] and built.left == []


def test_rule_21_an_ask_left_waiting_never_puts_back_what_was_asked_after_it(built):
    held = HeldBuild(built.docker)
    first = Asking(built.deploy)
    assert held.begun.wait(10)
    newer = Asking(lambda: built.deploy(OTHER_COMMIT))
    until(lambda: built.launches.asked_for.get(built.own.build) == OTHER_COMMIT)
    held.go.set()
    assert (first.answered(), newer.answered()) == (503, 202)
    assert [change for change in built.hosting.changes if change[0] == "name"] == [
        ("name", built.own.uuid, OTHER_COMMIT)
    ]


@pytest.mark.parametrize("stopped", ["before the build", "after the build", "after the name"])
def test_rule_21_an_ask_after_a_restart_finishes_what_was_left(built, tmp_path, stopped):
    own, docker = built.own, built.docker
    if stopped == "before the build":
        labels = {LABEL: KIND_APP_BUILD, CLIENT_LABEL: "client-a", COMMIT_LABEL: COMMIT}
        expiry = built.launches.now() + timedelta(hours=1)
        docker.networks_[own.build] = (
            "10.240.9.0/28",
            labels | {EXPIRES_LABEL: expiry.isoformat()},
        )
    else:
        broken = "name_image" if stopped == "after the build" else "start"
        working = getattr(built.hosting, broken)

        def stops(*given):
            raise VendorFailed("made up")

        setattr(built.hosting, broken, stops)
        assert built.deploy() == 503
        setattr(built.hosting, broken, working)
    built.launches.journal = Journal(tmp_path / "state")
    built.launches.asked_for.clear()
    assert built.deploy() == 202
    assert built.built == [COMMIT]
    assert built.left == []


def test_rule_21_a_build_network_a_restart_left_is_reaped_at_its_time_limit(built, tmp_path):
    name = built.own.build
    expiry = built.launches.now() + timedelta(seconds=60)
    labels = {LABEL: KIND_APP_BUILD, CLIENT_LABEL: "client-a", COMMIT_LABEL: COMMIT}
    built.docker.networks_[name] = (
        "10.240.9.0/28",
        labels | {EXPIRES_LABEL: expiry.isoformat()},
    )
    restarted = fake_launches(tmp_path, docker=built.docker, code=built.code)
    assert reap(restarted) == []
    restarted.now.move(60)
    # One whose build is going on in this landlord is left, whatever its time limit says.
    restarted.migrating[name] = ("client-a", 1, 1)
    assert reap(restarted) == []
    restarted.migrating.clear()
    assert reap(restarted) == [name]
    assert built.left == []
