"""Rule 25: the landlord acts only on what the ask names. A GitHub token reaches the one repository
the name stands for, with the least a round needs; a deploy or a set reaches the one application."""

import json
from datetime import UTC, datetime

from sds.landlord.clients import Repository
from sds.landlord.coolify import Coolify
from sds.landlord.github_app import GitHubApp
from tests.landlord.conftest import COMMIT, FakeSender, Placed, made_up_token, outbound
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
