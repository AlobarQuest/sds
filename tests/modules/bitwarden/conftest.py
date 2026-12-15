"""A fake Bitwarden SDK, and made-up clients, IDs, values, and a token. Nothing here is real.

Every ID and the token are made when a test runs; the token has the BWS access token's shape, and
the parts read it from a made-up placed source that counts its reads. The fake answers with the
SDK's own reply classes, so a test's reply has the shape the real SDK gives.
"""

import json
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from bitwarden_sdk import (
    AccessTokenLoginResponse,
    ResponseForAccessTokenLoginResponse,
    ResponseForSecretIdentifiersResponse,
    ResponseForSecretResponse,
    ResponseForSecretsDeleteResponse,
    SecretDeleteResponse,
    SecretIdentifierResponse,
    SecretIdentifiersResponse,
    SecretResponse,
    SecretsDeleteResponse,
)

from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.store import BitwardenStore
from sds.modules.bitwarden.temporary import BitwardenTemporarySecrets, temporary_key
from sds.modules.bitwarden.writer import BitwardenWriter
from tests.identity_and_secrets.placed_file.conftest import Source, source_of

API = "https://api.made-up.example"
IDENTITY = "https://identity.made-up.example"
MADE_UP_VALUE = "made-up-database-password"
WORK = "made-up rotation of the database password"


def an_id() -> str:
    return str(uuid.uuid4())


def a_token() -> SecretValue:
    """A made-up token of the BWS access token's shape: "0.", a UUID, ".", a client secret, ":",
    and a key."""
    return SecretValue(
        f"0.{uuid.uuid4()}.madeupsecret{secrets.token_hex(8)}:{secrets.token_hex(8)}"
    )


def not_found() -> Exception:
    """The exception the SDK raises when Bitwarden answers 404 for a secret's ID."""
    body = json.dumps({"message": "Resource not found.", "object": "error"})
    return Exception(f"Received error message from server: [404 Not Found] {body}")


def logged_in() -> ResponseForAccessTokenLoginResponse:
    return ResponseForAccessTokenLoginResponse(True, AccessTokenLoginResponse(True, False, False))


def secret(
    secret_id: str,
    organization_id: str,
    project_id: str | None,
    value: str = MADE_UP_VALUE,
    key: str = "made_up_key",
    note: str = "",
) -> object:
    now = datetime.now(UTC)
    data = SecretResponse(
        now,
        uuid.UUID(secret_id),
        key,
        note,
        uuid.UUID(organization_id),
        now,
        value,
        None if project_id is None else uuid.UUID(project_id),
    )
    return ResponseForSecretResponse(True, data)


@dataclass
class FakeSdk:
    """Answers a read from `replies` by ID; an ID it doesn't hold gets Bitwarden's 404. A reply
    that's an exception is raised. Every call is kept in `calls`, in order.

    An update is answered from `update_replies` when it holds the ID. Otherwise it does what
    Bitwarden's server does: an ID it doesn't hold gets the 404, and one it holds gets the key,
    note, and value sent, in the first project sent or in no project when none is sent
    (bitwarden/server, `SecretUpdateRequestModel.ToSecret`); it's read that way after, and its
    reply is the secret as it now is.

    A list answers with every secret it holds, or with `list_reply` when that's set; a Python list
    there gives its replies in order, one for each list, and then every secret it holds. A create
    makes the secret under a new ID and answers with it; when `create_reply` is set, the secret is
    made all the same and `create_reply` is the answer, so an exception there is a create that
    landed and whose reply was lost. A delete of IDs it holds removes them and answers that each was
    deleted, or answers with `delete_reply` when that's set; an ID it doesn't hold gets the 404.
    """

    replies: dict[str, object] = field(default_factory=dict)
    update_replies: dict[str, object] = field(default_factory=dict)
    login_reply: object = field(default_factory=logged_in)
    list_reply: object = None
    create_reply: object = None
    delete_reply: object = None
    calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = field(default_factory=list)

    def list_secrets(self, *args: object, **kwargs: object) -> object:
        self.calls.append(("list_secrets", args, kwargs))
        if isinstance(self.list_reply, list):
            return _given(self.list_reply.pop(0)) if self.list_reply else self._listed()
        if self.list_reply is not None:
            return _given(self.list_reply)
        return self._listed()

    def _listed(self) -> object:
        held = [
            SecretIdentifierResponse(
                data.id,
                data.key,
                data.organization_id,
                [] if data.project_id is None else [data.project_id],
            )
            for data in self.held()
        ]
        return ResponseForSecretIdentifiersResponse(True, SecretIdentifiersResponse(held))

    def create(self, *args: object, **kwargs: object) -> object:
        self.calls.append(("create", args, kwargs))
        organization_id, key, value, note, project_ids = args
        projects = project_ids if isinstance(project_ids, list) else []
        project = str(projects[0]) if projects else None
        new_id = an_id()
        made = secret(new_id, str(organization_id), project, str(value), str(key), str(note))
        self.replies[new_id] = made
        return made if self.create_reply is None else _given(self.create_reply)

    def delete(self, *args: object, **kwargs: object) -> object:
        self.calls.append(("delete", args, kwargs))
        (secret_ids,) = args
        assert isinstance(secret_ids, list)
        if not all(str(each) in self.replies for each in secret_ids):
            raise not_found()
        for each in secret_ids:
            del self.replies[str(each)]
        if self.delete_reply is not None:
            return _given(self.delete_reply)
        deleted = [SecretDeleteResponse(uuid.UUID(str(each))) for each in secret_ids]
        return ResponseForSecretsDeleteResponse(True, SecretsDeleteResponse(deleted))

    def held(self) -> list[SecretResponse]:
        """Every secret the fake holds."""
        return [
            reply.data
            for reply in self.replies.values()
            if isinstance(reply, ResponseForSecretResponse)
            and isinstance(reply.data, SecretResponse)
        ]

    def update(self, *args: object, **kwargs: object) -> object:
        self.calls.append(("update", args, kwargs))
        organization_id, secret_id, key, value, note, project_ids = args
        if str(secret_id) in self.update_replies:
            return _given(self.update_replies[str(secret_id)])
        if not isinstance(self.replies.get(str(secret_id)), ResponseForSecretResponse):
            raise not_found()
        projects = project_ids if isinstance(project_ids, list) else []
        project = str(projects[0]) if projects else None
        updated = secret(
            str(secret_id), str(organization_id), project, str(value), str(key), str(note)
        )
        self.replies[str(secret_id)] = updated
        return updated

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
    other_project_id: str
    ids: dict[str, str]
    token: SecretValue
    source: Source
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
            "token": self.source,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenStore(**parts)

    def writer(self, **changed: object) -> BitwardenWriter:
        # Any: as for `store`.
        parts: dict[str, Any] = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": self.ids,
            "writable": {"database_password"},
            "token": self.source,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenWriter(**parts)

    def temporary(self, **changed: object) -> BitwardenTemporarySecrets:
        # Any: as for `store`.
        parts: dict[str, Any] = {
            "client": self.client,
            "organization_id": self.organization_id,
            "project_id": self.project_id,
            "ids": self.ids,
            "writable": {"database_password"},
            "token": self.source,
            "api_url": API,
            "identity_url": IDENTITY,
            "sdk": self.factory,
        }
        parts.update(changed)
        return BitwardenTemporarySecrets(**parts)

    def holds_temporary(
        self,
        work: str = WORK,
        name: str = "database_password",
        value: str = MADE_UP_VALUE,
        project_id: str | None = None,
        key: str | None = None,
    ) -> str:
        """Puts a temporary secret for `work` and `name` at Bitwarden, in SDS's own project unless
        another is given, and returns its new ID."""
        secret_id = an_id()
        self.sdk.replies[secret_id] = self.secret(
            secret_id,
            self.organization_id,
            self.project_id if project_id is None else project_id,
            value,
            temporary_key(work, name) if key is None else key,
        )
        return secret_id

    an_id = staticmethod(an_id)
    secret = staticmethod(secret)

    def holds(
        self, name: str, value: str = MADE_UP_VALUE, key: str = "made_up_key", note: str = ""
    ) -> str:
        """Puts `value`, with `key` and `note`, at Bitwarden under the ID the map gives `name`,
        and returns that ID."""
        self.sdk.replies[self.ids[name]] = self.secret(
            self.ids[name], self.organization_id, self.project_id, value, key, note
        )
        return self.ids[name]

    def value_at(self, name: str) -> str:
        """The value the fake Bitwarden holds for `name`."""
        reply = self.sdk.replies[self.ids[name]]
        assert isinstance(reply, ResponseForSecretResponse)
        assert isinstance(reply.data, SecretResponse)
        return reply.data.value


@pytest.fixture
def made() -> Made:
    token = a_token()
    return Made(
        client=Client("made_up_client", "made-up identification"),
        organization_id=an_id(),
        project_id=an_id(),
        other_project_id=an_id(),
        ids={"database_password": an_id(), "api_key": an_id()},
        token=token,
        source=source_of(token),
        sdk=FakeSdk(),
    )
