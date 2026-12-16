"""A fake Bitwarden SDK, made-up secrets, IDs, and a token. Nothing here is real.

The fake answers with the SDK's own reply classes, so a test's reply has the shape the real SDK
gives. Every ID and the token are made when a test runs; the token has the BWS access token's
shape.
"""

import json
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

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

MADE_UP_VALUE = "made-up-database-password"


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
