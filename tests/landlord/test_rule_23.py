"""Rule 23: a secret never appears in a log. Served with the real adapters over a fake sender,
nothing the landlord writes holds the client's credential, the App key, the App's JWT, the Coolify
token, a GitHub token, or a set value, whether the vendor answers, fails, or echoes what it got.
The GitHub token that fetches a member's code goes only into GitHub's Authorization header, never
into a launch, and a placed value only into its file."""

import json
from datetime import UTC, datetime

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
from sds.modules.github.branch_writer import blob_id
from tests.landlord.conftest import (
    COMMIT,
    MEMBERS_FILES,
    PINNED_IMAGE,
    FakeDocker,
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
    github_sender, coolify_sender = FakeSender(*github_replies), FakeSender(*coolify_replies)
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


def github_code_sender(files, sent):
    """GitHub's git API for `files`, answered by each request's path, recording each request."""
    blobs = {blob_id(content): content for _, content in files.values()}

    def sender(method, url, headers, body, timeout, largest_body=None):
        sent.append((url, dict(headers)))
        path = url.removeprefix("https://api.github.com")
        if "/git/trees/" in path:
            tree = [
                {"path": p, "mode": m, "type": "blob", "sha": blob_id(c), "size": len(c)}
                for p, (m, c) in files.items()
            ]
            return Reply(200, json.dumps({"tree": tree, "truncated": False}).encode())
        return Reply(200, blobs[path.rsplit("/", 1)[1]])

    return sender


def test_rule_23_no_token_or_placed_value_reaches_a_launch_or_a_log_line(tmp_path, capfd):
    tokens, sent = FakeTokens(), []
    code = GitHubCode(tokens, outbound(github_code_sender(MEMBERS_FILES, sent)))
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
    assert {headers["Authorization"] for _, headers in sent} == {f"Bearer {tokens.token}"}
    created = repr(docker.created)
    archives = b"".join(docker.put)
    written = "".join(capfd.readouterr())
    assert tokens.token not in created and tokens.token.encode() not in archives
    assert [secret for secret in [tokens.token, VALUE, *credentials] if secret in written] == []


def test_rule_23_a_launchs_container_is_created_with_no_environment_of_the_landlords(
    docker_api,
):
    docker_api.replies.append((201, b"{}"))
    new = NewContainer(PINNED_IMAGE, ("sleep", "60"), {}, "launch-x", 1000, 512, "/work")
    Docker(docker_api.path).create_container("launch-x", new)
    [(_, _, body)] = docker_api.asked
    assert json.loads(body)["Env"] == []
