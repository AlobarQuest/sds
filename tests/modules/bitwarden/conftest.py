"""A fake Bitwarden SDK, and made-up clients, IDs, values, and a token. Nothing here is real.

Every ID and the token are made when a test runs. The fake answers with the SDK's own reply
classes, so a test's reply has the shape the real SDK gives.
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from bitwarden_sdk import (
    AccessTokenLoginResponse,
    ResponseForAccessTokenLoginResponse,
    ResponseForSecretResponse,
    SecretResponse,
)

from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.store import BitwardenStore

API = "https://api.made-up.example"
IDENTITY = "https://identity.made-up.example"
MADE_UP_VALUE = "made-up-database-password"


def an_id() -> str:
    return str(uuid.uuid4())


def not_found() -> Exception:
    """The exception the SDK raises when Bitwarden answers 404 for a secret's ID."""
    body = json.dumps({"message": "Resource not found.", "object": "error"})
    return Exception(f"Received error message from server: [404 Not Found] {body}")


def logged_in() -> ResponseForAccessTokenLoginResponse:
    return ResponseForAccessTokenLoginResponse(True, AccessTokenLoginResponse(True, False, False))


def secret(
    secret_id: str, organization_id: str, project_id: str, value: str = MADE_UP_VALUE
) -> object:
    now = datetime.now(UTC)
    data = SecretResponse(
        now,
        uuid.UUID(secret_id),
        "made_up_key",
        "",
        uuid.UUID(organization_id),
        now,
        value,
        uuid.UUID(project_id),
    )
    return ResponseForSecretResponse(True, data)


@dataclass
class FakeSdk:
    """Answers a read from `replies` by ID; an ID it doesn't hold gets Bitwarden's 404. A reply
    that's an exception is raised. Every call is kept in `calls`, in order."""

    replies: dict[str, object] = field(default_factory=dict)
    login_reply: object = field(default_factory=logged_in)
    calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = field(default_factory=list)

    def login(self, *args: object, **kwargs: object) -> object:
        self.calls.append(("login", args, kwargs))
        return _given(self.login_reply)

    def get(self, *args: object, **kwargs: object) -> object:
        self.calls.append(("get", args, kwargs))
        secret_id = args[0] if args else kwargs.get("secret_id")
        return _given(self.replies.get(str(secret_id), not_found()))


def _given(reply: object) -> object:
    if isinstance(reply, BaseException):
        raise reply
    return reply


@dataclass
class Made:
    """One client's made-up store parts, and the fake that stands for Bitwarden."""

    client: Client
    organization_id: str
    project_id: str
    ids: dict[str, str]
    token: SecretValue
    sdk: FakeSdk
    built_for: list[tuple[str, str]] = field(default_factory=list)

    def factory(self, api_url: str, identity_url: str) -> FakeSdk:
        self.built_for.append((api_url, identity_url))
        return self.sdk

    def store(self, **changed: object) -> BitwardenStore:
        # Any: a test gives a part of the wrong type on purpose, to see it refused.
        parts: dict[str, Any] = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": self.ids,
            "token": self.token,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenStore(**parts)

    an_id = staticmethod(an_id)
    secret = staticmethod(secret)

    def holds(self, name: str, value: str = MADE_UP_VALUE) -> str:
        """Puts `value` at Bitwarden under the ID the map gives `name`, and returns that ID."""
        self.sdk.replies[self.ids[name]] = self.secret(
            self.ids[name], self.organization_id, self.project_id, value
        )
        return self.ids[name]


@pytest.fixture
def made() -> Made:
    return Made(
        client=Client("made_up_client", "made-up identification"),
        organization_id=an_id(),
        project_id=an_id(),
        ids={"database_password": an_id(), "api_key": an_id()},
        token=SecretValue(f"made-up-bitwarden-token-{uuid.uuid4().hex}"),
        sdk=FakeSdk(),
    )
