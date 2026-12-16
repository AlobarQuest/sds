"""Rule 25: the landlord acts only on what the ask names. A GitHub token reaches the one repository
the name stands for, with the least a round needs; a deploy or a set reaches the one application. A
launch ask acts on the one launch named, and the reaper names each launch before it removes it."""

import json
from datetime import UTC, datetime

from sds.identity_and_secrets.landlord_launch import REMOVE_PATH
from sds.identity_and_secrets.landlord_launch_run import CLOSE_PATH
from sds.landlord.clients import Repository
from sds.landlord.coolify import Coolify
from sds.landlord.github_app import GitHubApp
from sds.landlord.reaper import reap
from tests.landlord.conftest import (
    COMMIT,
    FakeSender,
    Placed,
    log_lines,
    made_up_token,
    outbound,
    started,
)
from tests.landlord.test_coolify import HOST, PINNED, SET, STARTED, TOKEN
from tests.landlord.test_github_app import github_reply

LEAST = {
    "contents": "write",
    "pull_requests": "write",
    "checks": "read",
    "metadata": "read",
}


def test_rule_25_a_token_is_asked_for_the_one_repository_with_the_least_a_round_needs(app_key):
    sender = FakeSender(github_reply(made_up_token()))
    now = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
    GitHubApp("12345", Placed(app_key[0]), outbound(sender), now=lambda: now).token_for(
        Repository("made-up-owner/a-web", 101)
    )
    assert json.loads(sender.sent[0].body) == {"repositories": ["a-web"], "permissions": LEAST}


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


def test_rule_25_a_launchs_copy_is_fetched_for_the_one_repository_and_commit_asked(landlord):
    started(landlord)
    assert landlord.launches.code.asked == [("made-up-owner/a-web", COMMIT)]
