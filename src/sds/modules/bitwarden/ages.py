"""When a secret last changed, at Bitwarden (house rule 2; App Wardens' security standards; rules
12, 26, and 30).

A `BitwardenAges` is a `ReadsAges`: `changed_at` asks Bitwarden for the secret by the ID its map
gives the name, in the project it's given, and gives the date Bitwarden says it last changed. The
instance gives one SDS's own project for the client, for the secrets SDS rotates, and one the
client's other project, for the client's own secrets, which the instance's token only reads. It
never reads or gives the value. Its parts, login, and calls are its `account.Account`'s.
"""

from collections.abc import Callable, Mapping

from sds.identity_and_secrets.placed_file import PlacedCredential
from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.account import Account, NotThere
from sds.modules.bitwarden.replies import Unusable, revised_in
from sds.modules.bitwarden.sdk import Sdk, real_sdk


class BitwardenAges:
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

    def changed_at(self, name: str) -> ChangedAnswer:
        account = self._account
        secret_id = account.ids.get(name)
        if secret_id is None:
            return ChangedAnswer(name, Changed.NOT_THERE)
        try:
            reply = account.get(secret_id)
            revised = revised_in(reply, secret_id, account.organization_id, account.project_id)
        except NotThere:
            return ChangedAnswer(name, Changed.NOT_THERE)
        except Unusable as unusable:
            # Not swallowed: a failed or unusable call is couldn't check, the third answer, with
            # its reason, which names what's wrong and never a field's text. Nothing here logs.
            return ChangedAnswer(name, Changed.COULDNT_CHECK, reason=account.reason(unusable))
        return ChangedAnswer(name, Changed.AT, at=revised)

    def __repr__(self) -> str:
        return f"BitwardenAges(client={self.client.name!r})"

    __str__ = __repr__
