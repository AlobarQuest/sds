"""A rotation's temporary secret at Bitwarden, in SDS's own project for the client (rules 21, 23,
25, 26, and 30).

A `BitwardenTemporarySecrets` is a `TemporarySecrets`, built, like the writer, on SDS's own project
for the client, with the map of SDS's own secrets' names to their IDs and the set of names it may
rotate. It may also be built with `copies`: the names of the copies a swap keeps of an old value,
each with the name it may rotate that it copies. A copy is a temporary secret too, so its name has
no ID in the map, and it's never a name the writer may write. Make creates the temporary secret,
Release reads it and writes into it by its ID, and Watch and report deletes it. Each step names the
work and the main secret's name, which must be in the set or be a copy's; any other name is refused
before Bitwarden is asked. It never reads or writes a main secret: the store and the writer, built
on SDS's own project, do that by name.

The temporary secret's key is `temporary_key(work, name)`: the main secret's name and the work's
fingerprint. It holds no value and nothing the work's name holds, and a retry gives the same key.

A create first lists the organization's secrets and keeps those with that key whose projects are
exactly SDS's own project, since Bitwarden's create has no condition and one whose reply is lost
may have landed (rule 21). None: it makes the secret, with that key and no note, in SDS's own
project, then lists again: unless the new secret is the only one with that key there, it's couldn't
check. One: it reads that secret to check it, then writes the value into it. More: couldn't check,
and nothing is sent. A list that fails is couldn't check, never none.

A create that answers created names a secret with that key, in SDS's own project, that was the
only one with that key there in its last list. That doesn't rule out a create for the same work
and name at the same time writing a different value into it, or making a second secret later. One
create for each work and name at a time is the caller's to ensure.

A read, a write, or a delete by ID refuses, before Bitwarden is asked, an ID that isn't a UUID or
that is one of the map's IDs, so a main secret is never deleted. It then reads the secret and
refuses one that isn't in SDS's own project for the client or whose key isn't the temporary key
for that work and name: those checks stand where the map would, because the ID comes from the
work's record. A write by ID is the writer's `write_into`. A delete sends that one ID, and its
reply must show that ID deleted with no error. An ID the token can't read is refused for a read or
a write, and not there for a delete: it's already deleted, wrong, or out of reach, which look the
same, so the caller, which holds the record, decides.

The caller writes in the record what a delete will delete before it asks (rule 25), and keeps the
temporary secret's ID there, never in settings. Once a create, a write, or a delete is sent, a
failure is couldn't check, never refused, because it may have landed.
"""

import re
from collections.abc import Callable, Mapping, Set
from types import MappingProxyType
from typing import Final
from uuid import UUID

from sds.identity_and_secrets.placed_file import PlacedCredential
from sds.identity_and_secrets.store import (
    Create,
    CreateAnswer,
    Delete,
    DeleteAnswer,
    TemporaryRead,
    TemporaryReadAnswer,
    Write,
    WriteAnswer,
)
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.instance.setting_names import is_a_name
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.account import Account, NotThere, is_an_id
from sds.modules.bitwarden.replies import (
    Elsewhere,
    KeyAndNote,
    Unusable,
    check_deleted,
    created_in,
    identifiers_in,
    key_and_note_in,
    value_in,
)
from sds.modules.bitwarden.sdk import Sdk, real_sdk
from sds.modules.bitwarden.writer import NO_SECRET, NOT_WRITABLE, checked_writable, write_into

NOT_AN_ID: Final = "the temporary secret's ID isn't a UUID in lowercase hex"
A_MAIN_SECRET: Final = "that ID is a main secret's, not a temporary secret's"
NOT_THE_TEMPORARY_SECRET: Final = (
    "Bitwarden's secret isn't the temporary secret for that work and name"
)
MORE_THAN_ONE: Final = "Bitwarden holds more than one temporary secret for that work and name"
NOT_LISTED: Final = "Bitwarden's list after the create didn't show the new secret"
CREATED_A_MAIN_SECRET: Final = "Bitwarden's reply to the create named a main secret"


def checked_copies(
    copies: object, rotated: frozenset[str], ids: Mapping[str, str]
) -> frozenset[str]:
    """The names of `copies`, once each is a secret's name with no ID in `ids` that copies a name
    in `rotated`; otherwise `ValueError`, naming the part."""
    if not isinstance(copies, Mapping):
        raise ValueError("the copies a swap keeps aren't a map of names")
    for copy, copied in copies.items():
        if not isinstance(copy, str) or not is_a_name(copy):
            raise ValueError("a copy a swap keeps isn't a secret's name")
        if copy in ids:
            raise ValueError(f"{copy}, a copy a swap keeps, has an ID in the map")
        if copied not in rotated:
            raise ValueError(f"{copy} copies a secret it may not write")
    return frozenset(copies)


def temporary_key(work: str, name: str) -> str:
    """The key of the temporary secret for `work` and the main secret `name`."""
    return f"sds-temporary-{name}-{fingerprint_of(work).sha256}"


class Refused(Exception):
    """A secret read by its ID that isn't the temporary secret asked for. The message is why."""


class BitwardenTemporarySecrets:
    __slots__ = ("client", "_account", "_writable")

    def __init__(
        self,
        client: Client,
        organization_id: str,
        project_id: str,
        ids: Mapping[str, str],
        writable: Set[str],
        token: PlacedCredential,
        api_url: str,
        identity_url: str,
        sdk: Callable[[str, str], Sdk] = real_sdk,
        copies: Mapping[str, str] = MappingProxyType({}),
    ) -> None:
        self._account = Account(
            client, organization_id, project_id, ids, token, api_url, identity_url, sdk
        )
        self.client = client
        rotated = checked_writable(writable, self._account.ids)
        self._writable = rotated | checked_copies(copies, rotated, self._account.ids)

    def create_temporary(self, work: str, name: str, value: SecretValue) -> CreateAnswer:
        if name not in self._writable:
            return CreateAnswer(name, Create.REFUSED, reason=NOT_WRITABLE)
        account = self._account
        key = temporary_key(work, name)
        try:
            found = self._found(key)
            if len(found) > 1:
                raise Unusable(MORE_THAN_ONE)
            if found:
                return self._write_found(work, name, found[0], value)
            secret_id = created_in(
                account.create(key, value), account.organization_id, account.project_id, key, value
            )
            if secret_id in account.ids.values():
                raise Unusable(CREATED_A_MAIN_SECRET)
            after = self._found(key)
            if secret_id not in after:
                raise Unusable(NOT_LISTED)
            if after != [secret_id]:
                raise Unusable(MORE_THAN_ONE)
        except Unusable as unusable:
            # Not swallowed: couldn't check is the third answer, with its reason, which names
            # what's wrong and never a field's text. Once the create is sent it may have landed,
            # so this is never refused. Nothing here logs.
            return CreateAnswer(name, Create.COULDNT_CHECK, reason=account.reason(unusable))
        return CreateAnswer(name, Create.CREATED, secret_id=secret_id)

    def read_temporary(self, work: str, name: str, secret_id: str) -> TemporaryReadAnswer:
        refused = self._refused_before_asking(name, secret_id)
        if refused:
            return TemporaryReadAnswer(name, TemporaryRead.REFUSED, reason=refused)
        account = self._account
        try:
            reply, _ = self._read(work, name, secret_id)
            value = value_in(reply, secret_id, account.organization_id, account.project_id)
        except NotThere:
            return TemporaryReadAnswer(name, TemporaryRead.REFUSED, reason=NO_SECRET)
        except Refused as refusal:
            return TemporaryReadAnswer(name, TemporaryRead.REFUSED, reason=str(refusal))
        except Unusable as unusable:
            # Not swallowed: as for a create, couldn't check with its reason.
            reason = account.reason(unusable)
            return TemporaryReadAnswer(name, TemporaryRead.COULDNT_CHECK, reason=reason)
        return TemporaryReadAnswer(name, TemporaryRead.THE_VALUE, value=SecretValue(value))

    def write_temporary(
        self, work: str, name: str, secret_id: str, value: SecretValue
    ) -> WriteAnswer:
        refused = self._refused_before_asking(name, secret_id)
        if refused:
            return WriteAnswer(name, Write.REFUSED, reason=refused)
        try:
            _, held = self._read(work, name, secret_id)
        except NotThere:
            return WriteAnswer(name, Write.REFUSED, reason=NO_SECRET)
        except Refused as refusal:
            return WriteAnswer(name, Write.REFUSED, reason=str(refusal))
        except Unusable as unusable:
            # Not swallowed: nothing was sent, and couldn't check is the third answer.
            reason = self._account.reason(unusable)
            return WriteAnswer(name, Write.COULDNT_CHECK, reason=reason)
        return write_into(self._account, name, secret_id, held, value)

    def delete_temporary(self, work: str, name: str, secret_id: str) -> DeleteAnswer:
        refused = self._refused_before_asking(name, secret_id)
        if refused:
            return DeleteAnswer(name, Delete.REFUSED, reason=refused)
        account = self._account
        try:
            self._read(work, name, secret_id)
        except NotThere:
            return DeleteAnswer(name, Delete.NOT_THERE)
        except Refused as refusal:
            return DeleteAnswer(name, Delete.REFUSED, reason=str(refusal))
        except Unusable as unusable:
            # Not swallowed: nothing was sent, and couldn't check is the third answer.
            return DeleteAnswer(name, Delete.COULDNT_CHECK, reason=account.reason(unusable))
        try:
            check_deleted(account.delete(secret_id), secret_id)
        except Unusable as unusable:
            # Not swallowed: as above. The delete may have landed, so this is never refused.
            return DeleteAnswer(name, Delete.COULDNT_CHECK, reason=account.reason(unusable))
        return DeleteAnswer(name, Delete.DELETED)

    def set_aside(self, name: str) -> tuple[SecretValue, ...] | None:
        """Each value held in a temporary secret for `name`, whatever its work, or None when
        Bitwarden couldn't check: a part that can't reach the record, which keeps the work's name
        and the temporary's ID, finds one by its key alone (`temporary_key`)."""
        if name not in self._writable:
            raise ValueError(NOT_WRITABLE)
        account = self._account
        keyed = re.compile(rf"sds-temporary-{name}-[0-9a-f]{{64}}")
        try:
            return tuple(
                SecretValue(
                    value_in(
                        account.get(secret_id),
                        secret_id,
                        account.organization_id,
                        account.project_id,
                    )
                )
                for secret_id in self._listed(lambda key: keyed.fullmatch(key) is not None)
            )
        except (Unusable, NotThere):
            # Not swallowed: None is couldn't check, which its caller never takes for none.
            return None

    def _found(self, key: str) -> list[str]:
        """The IDs of the secrets with `key` whose projects are exactly SDS's own project."""
        return self._listed(lambda each: each == key)

    def _listed(self, wanted: Callable[[str], bool]) -> list[str]:
        account = self._account
        return [
            each.secret_id
            for each in identifiers_in(account.identifiers(), account.organization_id)
            if wanted(each.key) and each.project_ids == (UUID(account.project_id),)
        ]

    def _refused_before_asking(self, name: str, secret_id: str) -> str:
        """Why a step by ID is refused before Bitwarden is asked, or nothing."""
        if name not in self._writable:
            return NOT_WRITABLE
        if not is_an_id(secret_id):
            return NOT_AN_ID
        if secret_id in self._account.ids.values():
            return A_MAIN_SECRET
        return ""

    def _read(self, work: str, name: str, secret_id: str) -> tuple[object, KeyAndNote]:
        """Bitwarden's reply for `secret_id`, and its key and note. Raises `Refused` when it isn't
        the temporary secret for `work` and `name` in SDS's own project for the client, as well as
        what `Account.get` and `key_and_note_in` raise."""
        account = self._account
        reply = account.get(secret_id)
        try:
            held = key_and_note_in(reply, secret_id, account.organization_id, account.project_id)
        except Elsewhere as elsewhere:
            raise Refused(str(elsewhere)) from None
        if held.key != temporary_key(work, name):
            raise Refused(NOT_THE_TEMPORARY_SECRET)
        return reply, held

    def _write_found(
        self, work: str, name: str, secret_id: str, value: SecretValue
    ) -> CreateAnswer:
        """Writes `value` into the temporary secret a create's list found, once a read confirms
        it. Raises `Unusable` when the read doesn't: the list and the read disagree."""
        if secret_id in self._account.ids.values():
            raise Unusable(A_MAIN_SECRET)
        try:
            _, held = self._read(work, name, secret_id)
        except NotThere:
            raise Unusable(NO_SECRET) from None
        except Refused as refusal:
            raise Unusable(str(refusal)) from None
        written = write_into(self._account, name, secret_id, held, value)
        if written.answer is Write.WRITTEN:
            return CreateAnswer(name, Create.CREATED, secret_id=secret_id)
        return CreateAnswer(name, Create.COULDNT_CHECK, reason=written.reason)

    def __repr__(self) -> str:
        return f"BitwardenTemporarySecrets(client={self.client.name!r})"

    __str__ = __repr__
