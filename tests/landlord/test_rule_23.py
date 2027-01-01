"""Rule 23: a secret never appears in a log. Served with the real adapters over a fake sender,
nothing the landlord writes holds the client's credential, the App key, the App's JWT, the Coolify
token, a GitHub token, or a set value, whether the vendor answers, fails, or echoes what it got.
The GitHub token that fetches a member's code goes only into GitHub's Authorization header, never
into a launch, and a placed value only into its file."""

import json
import stat
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch_read import READ_PATH
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.coolify import Coolify
from sds.landlord.docker import Docker
from sds.landlord.github_app import GitHubApp
from sds.landlord.members_code import GitHubCode
from sds.landlord.vendors import NewContainer
from tests.landlord.conftest import (
    ARCHIVE_TOKEN,
    COMMIT,
    MEMBERS_FILES,
    PINNED_IMAGE,
    FakeDocker,
    FakeGitHubCode,
    FakeHosting,
    FakeSender,
    FakeTokens,
    Placed,
    fake_launches,
    log_lines,
    made_up_credential,
    made_up_token,
    outbound,
    running_landlord,
    started,
)
from tests.landlord.test_coolify import HOST, PINNED, STARTED
from tests.landlord.test_github_app import github_reply

VERSION = Reply(200, b"4.7.13")
VALUE = "made-up-value-" + made_up_token()


def echoing(status, *secrets):
    """A vendor's reply whose body repeats what it was given."""
    return Reply(status, json.dumps({"message": " ".join(secrets)}).encode())


@pytest.mark.parametrize("outcome", ["answers", "fails", "echoes"])
def test_rule_23_no_secret_reaches_a_log_line(tmp_path, capfd, app_key, outcome):
    issued, coolify_token = made_up_token(), made_up_token()
    pem = app_key[0]
    if outcome == "answers":
        github_replies = [github_reply(issued)]
        coolify_replies = [PINNED, STARTED, Reply(201, b'[{"key": "MADE_UP", "value": "x"}]')]
    elif outcome == "fails":
        github_replies = [OSError("no route")]
        coolify_replies = [OSError("no route"), OSError("no route")]
    else:
        github_replies = [github_reply(issued, repositories=[{"full_name": issued}])]
        coolify_replies = [echoing(400, coolify_token), echoing(422, VALUE, coolify_token)]
    github_sender, coolify_sender = (
        FakeSender(*github_replies),
        FakeSender(VERSION, *coolify_replies),
    )
    now = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
    tokens = GitHubApp("12345", Placed(pem), outbound(github_sender), now=lambda: now)
    hosting = Coolify(HOST, Placed(coolify_token), outbound(coolify_sender))

    unknown = made_up_credential()

    with running_landlord(tmp_path, tokens, hosting) as landlord:
        landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
        landlord.ask(DEPLOY_PATH, {"resource": "a-web-app", "commit": COMMIT})
        landlord.ask(SET_PATH, {"resource": "a-web-app", "name": "MADE_UP", "value": VALUE})
        landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"}, credential=unknown)
        credentials = list(landlord.credentials.values())

    captured = capfd.readouterr()
    jwt = github_sender.sent[0].headers["Authorization"].removeprefix("Bearer ")
    written = captured.out + captured.err
    secrets = [*credentials, unknown, issued, coolify_token, VALUE, jwt, *pem.splitlines()[1:-1]]
    assert len(log_lines(captured)) >= 4
    assert [secret for secret in secrets if secret in written] == []


def test_rule_23_no_token_or_placed_value_reaches_a_launch_or_a_log_line(tmp_path, capfd):
    tokens, github = FakeTokens(), FakeGitHubCode(MEMBERS_FILES)
    code = GitHubCode(tokens, outbound(github))
    docker = FakeDocker(tmp_path / "docker")
    launches = fake_launches(tmp_path, docker=docker, code=code)
    with running_landlord(tmp_path, tokens, FakeHosting(), launches) as landlord:
        launch = started(landlord)
        landlord.ask(READ_PATH, {"launch": launch})
        docker.create_container(
            "appuuida1-1", NewContainer(PINNED_IMAGE, ("app",), {}, launch, 1, 1, "/")
        )
        placed = {"resource": "a-web-app", "name": "made-up-secret", "value": VALUE}
        assert landlord.ask(PLACE_PATH, placed)[0] == 200
        credentials = list(landlord.credentials.values())
    holding = {urlsplit(each.url).hostname for each in github.sent if tokens.token in repr(each)}
    assert holding == {"api.github.com"}
    created = repr(docker.created)
    archives = b"".join(docker.put)
    written = "".join(capfd.readouterr())
    assert tokens.token not in created and tokens.token.encode() not in archives
    held = [tokens.token, ARCHIVE_TOKEN, VALUE, *credentials]
    assert [secret for secret in held if secret in written] == []


def test_rule_23_a_launchs_container_is_created_with_no_environment_of_the_landlords(
    docker_api,
):
    docker_api.replies.append((201, b"{}"))
    new = NewContainer(PINNED_IMAGE, ("sleep", "60"), {}, "launch-x", 1000, 512, "/work")
    Docker(docker_api.path).create_container("launch-x", new)
    [(_, _, body)] = docker_api.asked
    assert json.loads(body)["Env"] == []


def test_rule_23_a_placed_value_is_in_its_own_file_alone_for_its_containers_user(landlord, docker):
    docker.networks_["client-a-apps"] = ("172.30.0.0/24", {})
    docker.create_container(
        "appuuida1-1", NewContainer(PINNED_IMAGE, ("app",), {}, "client-a-apps", 1, 1, "/")
    )
    placed = {"resource": "a-web-app", "name": "made-up-secret", "value": VALUE}
    assert landlord.ask(PLACE_PATH, placed)[0] == 200
    file = docker.containers_["appuuida1-1"].root / "run/sds/made-up-secret"
    assert file.read_text() == VALUE
    assert stat.S_IMODE(file.stat().st_mode) == 0o400
    assert VALUE not in repr(docker.executed)
