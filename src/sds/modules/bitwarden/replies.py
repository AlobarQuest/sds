"""Bitwarden's replies, checked before they're used (rule 30).

The shapes are the SDK's own, `bitwarden-sdk` 2.1.0's `schemas.py`: a login answers with a
`ResponseForAccessTokenLoginResponse`; a read, an update, and a create each with a
`ResponseForSecretResponse` whose data is a `SecretResponse`; a list with a
`ResponseForSecretIdentifiersResponse`, each identifier an ID, a key, an organization, and a list of
projects; and a delete with a `ResponseForSecretsDeleteResponse`, an ID and an optional `error` for
each secret. Each field used is checked by its type, not trusted from the SDK's class.

A secret in another organization or project, or in none, raises `Elsewhere`, a kind of `Unusable`:
a read by name can't use it, and a step on a temporary secret by its ID refuses it.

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

from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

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

from sds.checks.json_object import object_from
from sds.identity_and_secrets.values import SecretValue

# The field of Bitwarden's secret that dates its last change.
CHANGED_FIELD: Final = "revision_date"
NOT_FOUND: Final = "Received error message from server: [404 Not Found] "
NOT_FOUND_MESSAGE: Final = "Resource not found."


def is_not_found(error: Exception) -> bool:
    """Whether the SDK raised Bitwarden's own 404 for a secret's ID."""
    if type(error) is not Exception or len(error.args) != 1 or not isinstance(error.args[0], str):
        return False
    text = error.args[0]
    # text-branch: third-party error, no field; expires 2027-03-10; approved by Devon 2026-12-10
    if not text.startswith(NOT_FOUND):
        return False
    body = object_from(text.removeprefix(NOT_FOUND))
    return body is not None and body.get("message") == NOT_FOUND_MESSAGE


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


def revised_in(reply: object, secret_id: str, organization_id: str, project_id: str) -> datetime:
    """When the secret's value last changed, from a read's reply: Bitwarden's `CHANGED_FIELD`,
    with a zone. Raises `Unusable` when the reply isn't for `secret_id` in `organization_id` and
    `project_id`, or its date has no zone. The value isn't looked at."""
    data = _secret_in(reply, secret_id, organization_id, project_id)
    revised = getattr(data, CHANGED_FIELD)
    if type(revised) is not datetime or revised.utcoffset() is None:
        raise Unusable("Bitwarden's secret has no date of its last change with a zone")
    return revised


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


@dataclass(frozen=True)
class Identifier:
    """One secret as a list gives it: its ID, its key, and its projects. Never its value."""

    secret_id: str
    key: str
    project_ids: tuple[UUID, ...]


def identifiers_in(reply: object, organization_id: str) -> list[Identifier]:
    """Every secret a list's reply names. Raises `Unusable` when the reply, or any identifier in
    it, isn't the SDK's documented shape or isn't in `organization_id`: a list that can't be read
    whole can't show that a secret isn't there."""
    if not isinstance(reply, ResponseForSecretIdentifiersResponse) or reply.success is not True:
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    listed = reply.data
    if not isinstance(listed, SecretIdentifiersResponse) or not isinstance(listed.data, list):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    return [_identifier(each, organization_id) for each in listed.data]


def _identifier(each: object, organization_id: str) -> Identifier:
    if not isinstance(each, SecretIdentifierResponse) or not isinstance(each.id, UUID):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if not isinstance(each.key, str) or not isinstance(each.organization_id, UUID):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    projects = each.project_ids
    if not isinstance(projects, list) or not all(isinstance(p, UUID) for p in projects):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if each.organization_id != UUID(organization_id):
        raise Unusable("Bitwarden's list named a secret in another organization")
    return Identifier(str(each.id), each.key, tuple(projects))


def created_in(
    reply: object, organization_id: str, project_id: str, key: str, value: SecretValue
) -> str:
    """The new secret's ID from a create's reply. Raises `Unusable` unless the reply is a secret
    in `organization_id` and `project_id`, with `key`, no note, and the value sent."""
    data = _secret_in(reply, None, organization_id, project_id)
    shows_value = data.value == data.value.strip() and bool(data.value)
    if data.key != key or data.note or not shows_value or SecretValue(data.value) != value:
        raise Unusable("Bitwarden's reply to the create isn't what was sent")
    return str(data.id)


def check_deleted(reply: object, secret_id: str) -> None:
    """Raises `Unusable` unless a delete's reply shows the one secret `secret_id` deleted, with no
    error."""
    if not isinstance(reply, ResponseForSecretsDeleteResponse) or reply.success is not True:
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    deleted = reply.data
    if not isinstance(deleted, SecretsDeleteResponse) or not isinstance(deleted.data, list):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    match deleted.data:
        case [SecretDeleteResponse(id=UUID() as each, error=None)] if each == UUID(secret_id):
            return
    raise Unusable("Bitwarden's reply to the delete didn't show that one secret deleted")


def _secret_in(
    reply: object, secret_id: str | None, organization_id: str, project_id: str
) -> SecretResponse:
    """The reply's secret, for `secret_id`, or for any ID when that's `None`."""
    if not isinstance(reply, ResponseForSecretResponse) or reply.success is not True:
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    data = reply.data
    if not isinstance(data, SecretResponse) or not isinstance(data.id, UUID):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if not isinstance(data.organization_id, UUID) or not isinstance(data.value, str):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if not isinstance(data.key, str) or not isinstance(data.note, str):
        raise Unusable("Bitwarden's reply wasn't the SDK's documented shape")
    if secret_id is not None and data.id != UUID(secret_id):
        raise Unusable("Bitwarden answered for another secret")
    if data.organization_id != UUID(organization_id):
        raise Elsewhere("Bitwarden's secret is in another organization")
    _check_project(data.project_id, project_id)
    return data


def _check_project(project: object, project_id: str) -> None:
    if project is None:
        raise Elsewhere("Bitwarden's secret is in no project")
    if not isinstance(project, UUID):
        raise Unusable("Bitwarden's reply's project wasn't one project's ID")
    if project != UUID(project_id):
        raise Elsewhere("Bitwarden's secret is in another project")


class Unusable(Exception):
    """A reply that can't be used. The message names what's wrong, never a field's text."""


class Elsewhere(Unusable):
    """A secret that isn't in the organization and project asked for."""
