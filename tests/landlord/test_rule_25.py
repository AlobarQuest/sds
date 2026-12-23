"""Rule 25: the landlord acts only on what the ask names. A GitHub token reaches the one repository
the name stands for, with the least a round needs; a deploy or a set reaches the one application. A
launch ask acts on the one launch named. The reaper removes only what the landlord's own names and
labels say is its own, with an expiry it can read, and names each before it removes it."""

import json
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.landlord_launch import REMOVE_PATH
from sds.identity_and_secrets.landlord_launch_run import CLOSE_PATH, RUN_PATH
from sds.landlord.clients import Repository
from sds.landlord.coolify import Coolify
from sds.landlord.github_app import GitHubApp
from sds.landlord.launches import EXPIRES_LABEL, KIND_LAUNCH, KIND_PROBE, LABEL
from sds.landlord.members_code import GitHubCode
from sds.landlord.reaper import reap
from sds.landlord.vendors import NewContainer
from tests.fakes.github.conftest import archive_of
from tests.landlord.conftest import (
    COMMIT,
    PINNED_IMAGE,
    REPOSITORY,
    FakeGitHubCode,
    FakeSender,
    FakeTokens,
    Placed,
    json_reply,
    log_lines,
    made_up_token,
    outbound,
    started,
)
from tests.landlord.test_coolify import HOST, PINNED, SET, STARTED, TOKEN
from tests.landlord.test_github_app import github_reply
from tests.landlord.test_launches import run_body

LEAST = {
    "contents": "write",
    "pull_requests": "write",
    "checks": "read",
    "metadata": "read",
    "administration": "read",
}


def test_rule_25_a_token_is_asked_for_the_one_repository_with_the_least_a_round_needs(app_key):
    sender = FakeSender(github_reply(made_up_token()))
    now = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
    GitHubApp("12345", Placed(app_key[0]), outbound(sender), now=lambda: now).token_for(
        Repository("made-up-owner/a-web", 101)
    )
    assert json.loads(sender.sent[0].body) == {"repositories": ["a-web"], "permissions": LEAST}


def test_rule_25_a_token_to_read_with_is_asked_to_read_and_nothing_else(app_key):
    least = {"contents": "read", "metadata": "read"}
    sender = FakeSender(github_reply(made_up_token(), permissions=least))
    now = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
    github = GitHubApp("12345", Placed(app_key[0]), outbound(sender), now=lambda: now)
    github.read_token_for(Repository("made-up-owner/a-web", 101))
    assert json.loads(sender.sent[0].body) == {"repositories": ["a-web"], "permissions": least}


def test_rule_25_the_landlords_own_reads_of_a_members_code_ask_only_to_read():
    tokens = FakeTokens()
    files = {".gitattributes": ("100644", b"a export-ignore\n"), "a": ("100644", b"a\n")}
    github = FakeGitHubCode(files, archive_of({".gitattributes": files[".gitattributes"]}))
    code = GitHubCode(tokens, outbound(github))
    assert code.contents(REPOSITORY, COMMIT, code.tree(REPOSITORY, COMMIT)).keys() == files.keys()
    compared = {"status": "identical", "merge_base_commit": {"sha": COMMIT}}
    sender = FakeSender(json_reply(200, compared))
    assert GitHubCode(tokens, outbound(sender)).is_on_branch(REPOSITORY, "main", COMMIT)
    assert tokens.asked == tokens.reads and len(tokens.reads) == 3


def test_rule_25_a_deploy_and_a_set_reach_the_one_application_named():
    sender = FakeSender(PINNED, STARTED, SET)
    coolify = Coolify(HOST, Placed(TOKEN), outbound(sender))
    coolify.deploy("appuuida1", COMMIT)
    coolify.set_variable("appuuida1", "MADE_UP", "v")
    paths = [sent.url.removeprefix(f"https://{HOST}") for sent in sender.sent]
    assert paths == [
        "/api/v1/applications/appuuida1",
        "/api/v1/deploy?uuid=appuuida1",
        "/api/v1/applications/appuuida1/envs/bulk",
    ]


def test_rule_25_a_remove_or_a_close_acts_on_the_one_launch_named(landlord):
    docker = landlord.launches.docker
    first, second = started(landlord, number=1), started(landlord, number=2)
    assert landlord.ask(CLOSE_PATH, {"launch": first})[0] == 200
    assert docker.containers_[second].networks == [second]
    assert landlord.ask(REMOVE_PATH, {"launch": first})[0] == 200
    assert set(docker.containers_) == {second} and second in docker.networks_


def test_rule_25_the_reaper_names_each_launch_in_the_log_before_it_removes_it(landlord, capfd):
    docker = landlord.launches.docker
    expiring = started(landlord, number=1, time_limit_s=60)
    standing = started(landlord, number=2, time_limit_s=600)
    capfd.readouterr()
    landlord.launches.now.move(61)
    removed = []
    real_remove = docker.remove_container

    def remove(name):
        removed.append((name, [line["name"] for line in log_lines(capfd.readouterr())]))
        real_remove(name)

    docker.remove_container = remove
    reap(landlord.launches)
    assert removed == [(expiring, [expiring])]
    assert standing in docker.containers_


def test_rule_25_an_expired_launch_an_ask_finds_is_named_in_the_log_before_its_removed(
    landlord, capfd
):
    docker = landlord.launches.docker
    launch = started(landlord, time_limit_s=60)
    capfd.readouterr()
    landlord.launches.now.move(61)
    removed = []
    real_remove = docker.remove_container

    def remove(name):
        removed.append((name, [line["name"] for line in log_lines(capfd.readouterr())]))
        real_remove(name)

    docker.remove_container = remove
    assert landlord.ask(RUN_PATH, run_body(launch, 1, "say"))[0] == 410
    assert removed == [(launch, [launch])]


def landlords_label(name, kind, expires, network="someone-elses"):
    """A container `name` with the landlord's label as `kind`, expiring at `expires`."""
    return (
        name,
        NewContainer(
            PINNED_IMAGE, ("x",), {LABEL: kind, EXPIRES_LABEL: expires}, network, 1, 1, "/"
        ),
    )


PAST = "2026-12-15T19:00:00+00:00"


@pytest.mark.parametrize("kind", [KIND_LAUNCH, KIND_PROBE, "made-up-kind"])
def test_rule_25_the_reaper_never_removes_a_container_not_named_as_the_landlords(landlord, kind):
    docker = landlord.launches.docker
    docker.networks_["someone-elses"] = ("172.30.0.0/24", {})
    docker.create_container(*landlords_label("someone-elses-app", kind, PAST))
    assert reap(landlord.launches) == []
    assert "someone-elses-app" in docker.containers_


@pytest.mark.parametrize("expires", ["", "not-a-time", "2026-12-15T19:00:00"])
def test_rule_25_a_container_whose_expiry_the_reaper_cant_read_is_left_and_logged(
    landlord, capfd, expires
):
    docker = landlord.launches.docker
    docker.networks_["someone-elses"] = ("172.30.0.0/24", {})
    probe = "probe-launch-" + "a" * 32
    docker.create_container(*landlords_label(probe, KIND_PROBE, expires))
    capfd.readouterr()
    assert reap(landlord.launches) == []
    assert probe in docker.containers_
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["name"]) == ("its time limit can't be read, so it's left", probe)


def test_rule_25_a_network_whose_expiry_the_reaper_cant_read_is_left(landlord):
    docker = landlord.launches.docker
    network = "launch-" + "b" * 32
    docker.networks_[network] = ("10.240.9.0/28", {LABEL: KIND_LAUNCH, EXPIRES_LABEL: "never"})
    docker.networks_["someone-elses"] = ("10.240.8.0/28", {LABEL: KIND_LAUNCH, EXPIRES_LABEL: PAST})
    assert reap(landlord.launches) == []
    assert {network, "someone-elses"} <= set(docker.networks_)


def test_rule_25_a_launchs_copy_is_fetched_for_the_one_repository_and_commit_asked(landlord):
    started(landlord)
    assert landlord.launches.code.asked == [("made-up-owner/a-web", COMMIT)]
