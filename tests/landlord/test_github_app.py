"""The GitHub adapter: the App's JWT, signed RS256 with the key read where it's placed at each ask,
and one ask for an installation token. Its sender is a fake, so nothing reaches GitHub."""

import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Repository
from sds.landlord.github_app import PERMISSIONS, GitHubApp
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, made_up_token, outbound

NOW = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
REPOSITORY = Repository("made-up-owner/a-web", 101)


def github_reply(token, **changed):
    body = {
        "token": token,
        "expires_at": "2026-12-15T21:00:00Z",
        "permissions": dict(PERMISSIONS),
        "repository_selection": "selected",
        "repositories": [{"id": 1, "full_name": "made-up-owner/a-web"}],
    }
    return json_reply(201, body | changed)


def app(key, sender):
    return GitHubApp("12345", Placed(key), outbound(sender), now=lambda: NOW)


def test_a_token_is_issued_for_the_one_repository_and_its_expiry_is_read(app_key):
    token = made_up_token()
    sender = FakeSender(github_reply(token))
    issued = app(app_key[0], sender).token_for(REPOSITORY)
    assert issued.token == SecretValue(token)
    assert issued.expires_at == NOW + timedelta(hours=1)
    [sent] = sender.sent
    assert (sent.method, sent.url) == (
        "POST",
        "https://api.github.com/app/installations/101/access_tokens",
    )


def test_a_stateless_token_of_githubs_jwt_format_is_issued(app_key):
    # GitHub's format since 2026-10-02: `ghs_<app id>_<JWT>`, about 520 characters.
    token = "ghs_12345_" + ".".join("a" * 170 for _ in range(3))
    issued = app(app_key[0], FakeSender(github_reply(token))).token_for(REPOSITORY)
    assert issued.token == SecretValue(token)


def test_the_apps_jwt_is_signed_with_its_key_names_the_app_and_lasts_minutes(app_key):
    sender = FakeSender(github_reply(made_up_token()))
    app(app_key[0], sender).token_for(REPOSITORY)
    scheme, signed = sender.sent[0].headers["Authorization"].split(" ")
    assert scheme == "Bearer"
    claims = jwt.decode(
        signed, app_key[1], algorithms=["RS256"], options={"verify_exp": False, "verify_iat": False}
    )
    assert claims["iss"] == "12345"
    assert claims["iat"] <= NOW.timestamp() < claims["exp"] <= NOW.timestamp() + 600


def test_the_key_is_read_at_each_ask_so_a_new_one_is_used_without_a_restart(app_key):
    placed = Placed(app_key[0])
    sender = FakeSender(github_reply(made_up_token()), github_reply(made_up_token()))
    github = GitHubApp("12345", placed, outbound(sender), now=lambda: NOW)
    github.token_for(REPOSITORY)
    placed.value = None
    with pytest.raises(VendorFailed):
        github.token_for(REPOSITORY)
    assert len(sender.sent) == 1


def public_pem(app_key):
    return app_key[1].public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode().strip()


@pytest.mark.parametrize("key", [None, "not a key", public_pem])
def test_a_key_not_placed_or_that_cant_sign_gives_no_token_and_nothing_is_sent(app_key, key):
    sender = FakeSender()
    with pytest.raises(VendorFailed):
        app(key(app_key) if callable(key) else key, sender).token_for(REPOSITORY)
    assert sender.sent == []


def test_the_body_asked_for_is_json(app_key):
    sender = FakeSender(github_reply(made_up_token()))
    app(app_key[0], sender).token_for(REPOSITORY)
    assert json.loads(sender.sent[0].body)["repositories"] == ["a-web"]


def test_a_key_that_cant_sign_is_named_as_the_key_not_as_github(app_key, monkeypatch):
    def refuses(*args, **kwargs):
        raise jwt.PyJWTError("made-up")

    monkeypatch.setattr(jwt, "encode", refuses)
    with pytest.raises(VendorFailed, match="key"):
        app(app_key[0], FakeSender()).token_for(REPOSITORY)
