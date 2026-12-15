"""Writing a value into one of a client's existing secrets at Bitwarden (rules 21, 23, 25, 26, 30).

A `BitwardenWriter` is a `SecretWriter`: `write` hands it a secret's name and a `SecretValue`. It
writes only the names it was built with, each in its map, and refuses every other name before
Bitwarden is asked. That's SDS's side of writing only the secrets SDS makes for itself; Bitwarden's
side is the token's access to SDS's own project for the client, the project the writer is built
with. It writes into a secret that's already there, by the ID its map gives, and never makes or
deletes one; `temporary.BitwardenTemporarySecrets` makes and deletes a rotation's temporary secret,
and writes into it with this module's `write_into`.

`bitwarden-sdk` 2.1.0's update replaces the key, the value, and the note together
(`bitwarden_client.py`, `SecretsClient.update`). So a write reads the secret first and checks only
that it's the secret asked for, in the client's organization and SDS's own project for the client,
whatever value it holds; it then sends the secret's key and note unchanged, with that project. The
SDK trims the key and note before it sends them (`bitwarden-sm` 3.0.0, `src/secrets/update.rs`), so
a secret whose key or note has space around it would change: that's couldn't check, and nothing is
sent.

Bitwarden's update has no condition, so a key or note edited between the read and the update is
put back as it was read.

The update's reply must be the same secret, in SDS's own project for the client, with the key and
note sent and the value sent; anything else is couldn't check. Once the update is sent, a failure
is couldn't check, never refused, because the write may have landed. A write is safe to repeat.
"""

from collections.abc import Callable, Mapping, Set
from typing import Final

from sds.identity_and_secrets.placed_file import PlacedCredential
from sds.identity_and_secrets.store import Write, WriteAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.instance.setting_names import is_a_name
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.account import Account, NotThere
from sds.modules.bitwarden.replies import KeyAndNote, Unusable, check_landed, key_and_note_in
from sds.modules.bitwarden.sdk import Sdk, real_sdk

NOT_WRITABLE: Final = "this store doesn't write that secret"
NO_SECRET: Final = "Bitwarden holds no secret with its ID that the token can read"


class BitwardenWriter:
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
    ) -> None:
        self._account = Account(
            client, organization_id, project_id, ids, token, api_url, identity_url, sdk
        )
        self.client = client
        self._writable = checked_writable(writable, self._account.ids)

    def write_value(self, name: str, value: SecretValue) -> WriteAnswer:
        if name not in self._writable:
            return WriteAnswer(name, Write.REFUSED, reason=NOT_WRITABLE)
        account = self._account
        secret_id = account.ids[name]
        place = (secret_id, account.organization_id, account.project_id)
        try:
            held = key_and_note_in(account.get(secret_id), *place)
        except NotThere:
            return WriteAnswer(name, Write.REFUSED, reason=NO_SECRET)
        except Unusable as unusable:
            # Not swallowed: nothing was sent, and couldn't check is the third answer, with its
            # reason, which names what's wrong and never a field's text. Nothing here logs.
            return WriteAnswer(name, Write.COULDNT_CHECK, reason=account.reason(unusable))
        return write_into(account, name, secret_id, held, value)

    def __repr__(self) -> str:
        return f"BitwardenWriter(client={self.client.name!r})"

    __str__ = __repr__


def write_into(
    account: Account, name: str, secret_id: str, held: KeyAndNote, value: SecretValue
) -> WriteAnswer:
    """Sends `value` into `secret_id`, read before as holding `held`, with that key and note, and
    checks the reply: written, or couldn't check. The one write a name's secret and a temporary
    secret share."""
    try:
        reply = account.update(secret_id, held.key, value, held.note)
        check_landed(reply, secret_id, account.organization_id, account.project_id, held, value)
    except Unusable as unusable:
        # Not swallowed: couldn't check is the third answer, with its reason, which names what's
        # wrong and never a field's text. The update may have landed, so this is never refused.
        return WriteAnswer(name, Write.COULDNT_CHECK, reason=account.reason(unusable))
    return WriteAnswer(name, Write.WRITTEN)


def checked_writable(writable: object, ids: Mapping[str, str]) -> frozenset[str]:
    if not isinstance(writable, Set):
        raise ValueError("the names the store may write aren't a set of names")
    copied = frozenset(writable)
    if not copied:
        raise ValueError("the store may write no name")
    for name in copied:
        if not isinstance(name, str) or not is_a_name(name):
            raise ValueError("a name the store may write isn't a secret's name")
        if name not in ids:
            raise ValueError(f"{name}, a name the store may write, isn't in the map")
    return copied
