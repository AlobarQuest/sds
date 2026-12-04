"""Bitwarden's replies, checked before they're used (rule 30).

The shapes are the SDK's own, `bitwarden-sdk` 2.1.0's `schemas.py`: a login answers with a
`ResponseForAccessTokenLoginResponse`, and a read and an update each with a
`ResponseForSecretResponse` whose data is a `SecretResponse`. Each field used is checked by its
type, not trusted from the SDK's class.

A read's reply names at most one project: `SecretResponse.project_id` is one optional UUID
(`schemas.py`, lines 1085 and 1097), which the SDK's core fills with the first of the server's
projects for the secret (`bitwarden-sm` 3.0.0, `src/secrets/secret_response.rs`, lines 70-73).
Bitwarden's server refuses to put a secret in more than one project ("Only one project assignment
is supported.", bitwarden/server, `SecretCreateRequestModel.cs` line 46 and
`SecretUpdateRequestModel.cs` line 56). So a reply's project is the client's, another, or none.

Bitwarden's server answers 404 with the message `Resource not found.` for a secret's ID it doesn't
hold, and also for one the token can't read (bitwarden/server, `SecretsController.GetAsync` and
`ExceptionHandlerFilterAttribute`). The SDK raises a bare `Exception` with
`Received error message from server: [404 Not Found] ` and the server's body
(`bitwarden-core` 3.0.0, `src/error.rs`, line 25). Only that, with that body, is not there: a 404
from anything else, such as a wrong address, couldn't check.
"""

import json
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from bitwarden_sdk import (
    AccessTokenLoginResponse,
    ResponseForAccessTokenLoginResponse,
    ResponseForSecretResponse,
    SecretResponse,
)

from sds.identity_and_secrets.values import SecretValue

NOT_FOUND: Final = "Received error message from server: [404 Not Found] "
NOT_FOUND_MESSAGE: Final = "Resource not found."


def is_not_found(error: Exception) -> bool:
    """Whether the SDK raised Bitwarden's own 404 for a secret's ID."""
    if type(error) is not Exception or len(error.args) != 1 or not isinstance(error.args[0], str):
        return False
    text = error.args[0]
    if not text.startswith(NOT_FOUND):
        return False
    try:
        body = json.loads(text.removeprefix(NOT_FOUND))
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("message") == NOT_FOUND_MESSAGE


def login_worked(reply: object) -> bool:
    return (
        isinstance(reply, ResponseForAccessTokenLoginResponse)
        and reply.success is True
        and isinstance(reply.data, AccessTokenLoginResponse)
        and reply.data.authenticated is True
    )


def value_in(reply: object, secret_id: str, organization_id: str, project_id: str) -> str:
    """The secret's value from a read's reply. Raises `Unusable`, naming what's wrong, when the
    reply isn't for `secret_id` in `organization_id` and `project_id`, or its value isn't usable
    text."""
    data = _secret_in(reply, secret_id, organization_id, project_id)
    if not data.value:
        raise Unusable("Bitwarden's secret has an empty value")
    if data.value != data.value.strip():
        raise Unusable("Bitwarden's secret has space around its value")
    return data.value


@dataclass(frozen=True)
class KeyAndNote:
    """A secret's key and note, which a write sends back unchanged. Never its value."""

    key: str
    note: str


def key_and_note_in(
    reply: object, secret_id: str, organization_id: str, project_id: str
) -> KeyAndNote:
    """The key and note from a read's reply, for a write. Raises `Unusable` when the reply isn't
    for `secret_id` in `organization_id` and `project_id`, or the SDK would trim its key or note.
    The value isn't looked at: a write lands whatever the secret holds."""
    data = _secret_in(reply, secret_id, organization_id, project_id)
    if data.key != data.key.strip() or data.note != data.note.strip():
        raise Unusable("Bitwarden's secret has space around its key or note")
    return KeyAndNote(data.key, data.note)


def check_landed(
    reply: object,
    secret_id: str,
    organization_id: str,
    project_id: str,
    key_and_note: KeyAndNote,
    value: SecretValue,
) -> None:
    """Raises `Unusable` unless an update's reply is for `secret_id` in `organization_id` and
    `project_id`, with `key_and_note`'s key and note and the value sent."""
    data = _secret_in(reply, secret_id, organization_id, project_id)
    if KeyAndNote(data.key, data.note) != key_and_note:
        raise Unusable("Bitwarden's reply to the write changed the key or note")
    # A reply that can't be a `SecretValue` can't be the value sent, which always is one.
    if data.value != data.value.strip() or not data.value or SecretValue(data.value) != value:
        raise Unusable("Bitwarden's reply to the write didn't show the value")


def _secret_in(
    reply: object, secret_id: str, organization_id: str, project_id: str
) -> SecretResponse:
    if not isinstance(reply, ResponseForSecretResponse) or reply.success is not True:
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    data = reply.data
    if not isinstance(data, SecretResponse) or not isinstance(data.id, UUID):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if not isinstance(data.organization_id, UUID) or not isinstance(data.value, str):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if not isinstance(data.key, str) or not isinstance(data.note, str):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if data.id != UUID(secret_id):
        raise Unusable("Bitwarden answered for another secret")
    if data.organization_id != UUID(organization_id):
        raise Unusable("Bitwarden's secret is in another organization")
    _check_project(data.project_id, project_id)
    return data


def _check_project(project: object, project_id: str) -> None:
    if project is None:
        raise Unusable("Bitwarden's secret is in no project")
    if not isinstance(project, UUID):
        raise Unusable("Bitwarden's reply's project wasn't one project's ID")
    if project != UUID(project_id):
        raise Unusable("Bitwarden's secret is in another project")


class Unusable(Exception):
    """A reply that can't be used. The message names what's wrong, never a field's text."""
