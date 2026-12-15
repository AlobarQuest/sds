"""One client's secret store at Bitwarden, for reading (rules 12, 13, 23, 25, and 30).

A `BitwardenStore` is a `SecretStore`: `read` asks it for a secret by the name the code uses, and
it asks Bitwarden for the ID its map gives that name, and for nothing else. It never writes;
`writer.BitwardenWriter` does. Its parts, login, and calls are its `account.Account`'s.

A reply is used only for the secret asked for, in the client's organization and in the project the
store is built with: the client's other project, or SDS's own project for the client, where a
store reads the secret a rotation swaps by its name. Every client's projects are in one
organization, so the project is what keeps one client's store from reading another client's secret
(rule 12).
"""

from collections.abc import Callable, Mapping

from sds.identity_and_secrets.placed_file import PlacedCredential
from sds.identity_and_secrets.store import Read, StoreAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.account import Account, NotThere
from sds.modules.bitwarden.replies import Unusable, value_in
from sds.modules.bitwarden.sdk import Sdk, real_sdk


class BitwardenStore:
    __slots__ = ("client", "_account")

    def __init__(
        self,
        client: Client,
        organization_id: str,
        project_id: str,
        ids: Mapping[str, str],
        token: PlacedCredential,
        api_url: str,
        identity_url: str,
        sdk: Callable[[str, str], Sdk] = real_sdk,
    ) -> None:
        self._account = Account(
            client, organization_id, project_id, ids, token, api_url, identity_url, sdk
        )
        self.client = client

    def look_up(self, name: str) -> StoreAnswer:
        account = self._account
        secret_id = account.ids.get(name)
        if secret_id is None:
            return StoreAnswer(name, Read.NOT_THERE)
        try:
            reply = account.get(secret_id)
            value = value_in(reply, secret_id, account.organization_id, account.project_id)
        except NotThere:
            return StoreAnswer(name, Read.NOT_THERE)
        except Unusable as unusable:
            # Not swallowed: a failed or unusable call is couldn't check, the third answer, with
            # its reason, which names what's wrong and never a field's text. Nothing here logs.
            return StoreAnswer(name, Read.COULDNT_CHECK, reason=account.reason(unusable))
        return StoreAnswer(name, Read.THE_VALUE, value=SecretValue(value))

    def __repr__(self) -> str:
        return f"BitwardenStore(client={self.client.name!r})"

    __str__ = __repr__
