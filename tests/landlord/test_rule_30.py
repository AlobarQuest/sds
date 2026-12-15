"""Rule 30: what arrives from outside is checked before it's used. An ask whose body isn't exactly
its contract is a 400 and reaches no vendor; a vendor's reply not of its contract is couldn't
check, which the landlord answers 503 with no detail, never as started, set, or a token."""

from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.clients import Repository
from sds.landlord.coolify import Coolify
from sds.landlord.github_app import PERMISSIONS, GitHubApp
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import COMMIT, FakeSender, Placed, json_reply, made_up_token, outbound
from tests.landlord.test_coolify import HOST, PINNED, TOKEN
from tests.landlord.test_github_app import github_reply

GOOD = {
    GITHUB_TOKEN_PATH: {"resource": "a-web"},
    DEPLOY_PATH: {"resource": "a-web-app", "commit": COMMIT},
    SET_PATH: {"resource": "a-web-app", "name": "MADE_UP", "value": "v"},
}
NOT_JSON_OBJECTS = [
    b"",
    b"not json",
    b"[]",
    b'"a-web"',
    b'{"resource": "a-web", "resource": "a-web"}',
    b'{"resource": NaN}',
    b"\xff\xfe",
]
WRONG_FIELDS = {
    GITHUB_TOKEN_PATH: [
        {},
        {"resource": "A-Web"},
        {"resource": "-a-web"},
        {"resource": 7},
        {"resource": "a-web", "extra": "x"},
    ],
    DEPLOY_PATH: [
        {"resource": "a-web-app"},
        {"resource": "a-web-app", "commit": COMMIT.upper()},
        {"resource": "a-web-app", "commit": COMMIT[:7]},
        {"resource": "a-web-app", "commit": COMMIT, "force": True},
    ],
    SET_PATH: [
        {"resource": "a-web-app", "name": "MADE_UP"},
        {"resource": "a-web-app", "name": "1BAD", "value": "v"},
        {"resource": "a-web-app", "name": "MADE_UP", "value": "  "},
        {"resource": "a-web-app", "name": "MADE_UP", "value": 7},
        {"resource": "a-web-app", "name": "MADE_UP", "value": "v", "secret": True},
    ],
}


def nothing_asked(landlord):
    hosting = landlord.hosting
    return (landlord.tokens.asked, hosting.deployed, hosting.variables) == ([], [], [])


@pytest.mark.parametrize("path", list(GOOD))
@pytest.mark.parametrize("body", NOT_JSON_OBJECTS)
def test_rule_30_a_body_that_isnt_one_json_object_is_400(landlord, path, body):
    status, reply = landlord.ask(path, body)
    assert (status, reply) == (400, b"")
    assert nothing_asked(landlord)


@pytest.mark.parametrize(
    ("path", "body"), [(path, body) for path, bodies in WRONG_FIELDS.items() for body in bodies]
)
def test_rule_30_a_body_not_of_its_asks_contract_is_400(landlord, path, body):
    status, reply = landlord.ask(path, body)
    assert (status, reply) == (400, b"")
    assert nothing_asked(landlord)


@pytest.mark.parametrize("path", list(GOOD))
def test_rule_30_a_vendor_that_fails_is_503_with_no_detail(landlord, path):
    landlord.tokens.failing = landlord.hosting.failing = True
    assert landlord.ask(path, GOOD[path]) == (503, b"")


NOW = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "reply",
    [
        Reply(422, b"{}"),
        Reply(200, b"{}"),
        Reply(201, b"not json"),
        github_reply(None),
        github_reply("has space"),
        github_reply("x" * 256),
        github_reply(made_up_token(), expires_at="2026-12-15T21:00:00"),
        github_reply(made_up_token(), expires_at="2026-12-15T19:59:00Z"),
        github_reply(made_up_token(), expires_at="2026-12-15T21:06:00Z"),
        github_reply(made_up_token(), repositories=[]),
        github_reply(made_up_token(), repositories=[{"full_name": "made-up-owner/b-web"}]),
        github_reply(
            made_up_token(),
            repositories=[
                {"full_name": "made-up-owner/a-web"},
                {"full_name": "made-up-owner/b-web"},
            ],
        ),
        github_reply(made_up_token(), permissions=PERMISSIONS | {"administration": "write"}),
        OSError("no route"),
    ],
)
def test_rule_30_a_github_reply_not_of_its_contract_gives_no_token(app_key, reply):
    github = GitHubApp("12345", Placed(app_key[0]), outbound(FakeSender(reply)), now=lambda: NOW)
    with pytest.raises(VendorFailed):
        github.token_for(Repository("made-up-owner/a-web", 101))


@pytest.mark.parametrize(
    "replies",
    [
        [Reply(500, b"")],
        [json_reply(200, {"uuid": "appuuidb1"})],
        [json_reply(200, [])],
        [PINNED, json_reply(400, {"message": "x"})],
        [PINNED, json_reply(200, {"deployments": []})],
        [
            PINNED,
            json_reply(
                200,
                {"deployments": [{"resource_uuid": "appuuidb1", "deployment_uuid": "made-up"}]},
            ),
        ],
        [PINNED, json_reply(200, {"deployments": [{"resource_uuid": "appuuida1"}]})],
        [PINNED, Reply(200, b"not json")],
        [Reply(302, b"")],
    ],
)
def test_rule_30_a_coolify_deploy_reply_not_of_its_contract_isnt_started(replies):
    with pytest.raises(VendorFailed):
        Coolify(HOST, Placed(TOKEN), outbound(FakeSender(*replies))).deploy("appuuida1", COMMIT)


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(404, {"message": "Resource not found."}),
        json_reply(200, [{"key": "MADE_UP"}]),
        json_reply(201, {"key": "MADE_UP"}),
        json_reply(201, []),
        json_reply(201, [{"key": "OTHER"}]),
        json_reply(201, ["MADE_UP"]),
        Reply(201, b"not json"),
    ],
)
def test_rule_30_a_coolify_set_reply_not_of_its_contract_isnt_set(reply):
    with pytest.raises(VendorFailed):
        Coolify(HOST, Placed(TOKEN), outbound(FakeSender(reply))).set_variable(
            "appuuida1", "MADE_UP", "v"
        )
