"""Rule 21, for an app the landlord builds: the same deploy asked twice at once, again after its
caller stopped waiting, or again after the landlord restarted makes one build, and leaves nothing
behind."""

import threading
import time
from datetime import timedelta

import pytest

from sds.landlord.app_images import RUNS_WITHIN_S
from sds.landlord.journal import Journal
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    EXPIRES_LABEL,
    KIND_APP_BUILD,
    LABEL,
)
from sds.landlord.reaper import reap
from sds.landlord.setups import Deployments
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, fake_launches, log_lines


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
    until(lambda: OTHER_COMMIT in str(built.launches.asked_for.get(built.own.build)))
    held.go.set()
    assert (first.answered(), newer.answered()) == (503, 202)
    assert [change for change in built.hosting.changes if change[0] == "name"] == [
        ("name", built.own.uuid, OTHER_COMMIT)
    ]


def held_check(built, commit):
    """Holds the landlord's check of `commit`'s branch until it's let go; whether it began, and what
    lets it go."""
    is_on_branch = built.code.is_on_branch
    begun, go = threading.Event(), threading.Event()

    def checks(repository, branch, asked):
        if asked == commit and not begun.is_set():
            begun.set()
            assert go.wait(10)
        return is_on_branch(repository, branch, asked)

    built.code.is_on_branch = checks
    return begun, go


def test_rule_21_an_ask_held_up_in_its_branch_check_never_undoes_a_newer_deploy(built):
    begun, go = held_check(built, COMMIT)
    older = Asking(built.deploy)
    assert begun.wait(10)
    assert built.deploy(OTHER_COMMIT) == 202
    before = list(built.hosting.changes)
    go.set()
    assert older.answered() == 503
    assert built.hosting.changes == before and built.built == [OTHER_COMMIT]
    # Asked for again, it's the newest ask, as a rollback is.
    assert built.deploy() == 202
    assert built.hosting.named[built.own.uuid] == built.own.image(COMMIT)


def test_rule_21_a_newer_ask_thats_refused_doesnt_stop_the_older_one(built):
    built.code.off_branch.add(OTHER_COMMIT)
    held = HeldBuild(built.docker)
    older = Asking(built.deploy)
    assert held.begun.wait(10)
    assert built.deploy(OTHER_COMMIT) == 403
    held.go.set()
    assert older.answered() == 202
    assert built.built == [COMMIT]


class RollOut:
    """A deployment that the fake hosting is `seconds` at, once it `begins`; then `ends` is done.
    One of None seconds never ends."""

    def __init__(self, built, seconds, ends):
        self.built, self.seconds, self.ends = built, seconds, ends
        self.until = None
        built.hosting.deployments = self.deployments

    def begins(self):
        self.until = self.built.ticks.at + (self.seconds or float("inf"))

    def deployments(self, app):
        if self.until is not None and self.built.ticks.at >= self.until:
            self.until = None
            self.ends()
        return Deployments(self.until is not None, "finished")


@pytest.mark.parametrize("is_restarted", [False, True])
def test_rule_21_a_start_whose_reply_was_lost_isnt_asked_for_again(built, tmp_path, is_restarted):
    image = built.own.image(COMMIT)
    rolling = RollOut(built, 60, lambda: built.runs(image))

    def starts(app, image):
        rolling.begins()
        raise VendorFailed("Coolify gave no answer: NoAnswer")

    built.hosting.starts = starts
    assert built.deploy() == 503
    if is_restarted:
        built.launches.journal = Journal(tmp_path / "state")
        built.launches.asked_for.clear()
    assert built.deploy() == 202
    assert [change[0] for change in built.hosting.changes] == ["name", "start"]


def test_rule_21_a_deployment_that_never_ends_is_couldnt_check_with_no_second_start(built, capfd):
    rolling = RollOut(built, None, lambda: None)
    built.hosting.starts = lambda app, image: rolling.begins()
    assert (built.deploy(), built.deploy()) == (503, 503)
    assert "still under way" in log_lines(capfd.readouterr())[-1]["reason"]
    assert [change[0] for change in built.hosting.changes] == ["name", "start"]


def test_rule_21_anothers_deployment_ends_before_the_asks_own_one_start(built):
    """One of another commit, or a restart, asked for in Coolify: what runs is judged after it."""
    assert built.deploy(OTHER_COMMIT) == 202
    built.hosting.changes.clear()
    other = built.own.image(OTHER_COMMIT)
    rolling = RollOut(built, 60, lambda: built.runs(other))
    rolling.begins()
    began = built.ticks.at
    started = []
    built.hosting.starts = lambda app, image: (started.append(built.ticks.at), built.runs(image))
    assert built.deploy() == 202
    assert started == [pytest.approx(began + 60, abs=5)]
    assert [change[0] for change in built.hosting.changes] == ["name", "start"]


def test_rule_21_the_wait_for_a_deployment_and_the_look_for_the_image_share_one_limit(built):
    rolling = RollOut(built, RUNS_WITHIN_S - 50, lambda: None)
    rolling.begins()
    built.hosting.starts = lambda app, image: None
    assert built.deploy() == 503
    assert built.ticks.at == pytest.approx(RUNS_WITHIN_S, abs=5)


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
