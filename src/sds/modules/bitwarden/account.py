"""One client's account at Bitwarden: the parts it's built from, its login, and its calls.

The store, the writer, and the temporary secrets' part each hold one. Every part is checked when
it's built, and a bad one is refused by naming the part, never its value: IDs are UUIDs in lowercase
hex, names pass `is_a_name`, and addresses are `https://` with a host name and nothing that can hold
a credential or change what's asked: no user, query, or fragment, and no space, control character,
or backslash, which a URL parser drops or reads another way.

It holds where the client's access token is placed (D-168), never the token: each login reads the
placed source anew, checks the value has the BWS access token's shape (`BWS_ACCESS_TOKEN`), and
puts it only into the SDK's login, keeping it for that call alone. A source that's not there,
couldn't check, raises, gives what isn't an answer, or gives a value of another shape fails the
login as `Unusable`, naming which, never the value. It logs in at the first call that needs
Bitwarden and keeps that session until a call with it fails, when the next call logs in again and
so reads the token anew, which is how a token rotated in place takes effect; a late failure from an
older session leaves a newer one. Calls at once share one login. A login, a read, an update, a
list, a create, or a delete is made once per call. The SDK stops each at its time limit, which is a
failure like any other: couldn't check, and the next call logs in again.

An SDK error's text can hold what was sent, so a failure's reason names only the error's type. A
reason is redacted of any text of a secret's shape all the same.
"""

import re
import threading
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final
from urllib.parse import urlsplit
from uuid import UUID

from sds.checks.secret_shapes import BWS_ACCESS_TOKEN, redacted
from sds.identity_and_secrets.placed_file import PlacedCredential, read_placed
from sds.identity_and_secrets.uuids import UUID_HEX
from sds.identity_and_secrets.values import SecretValue
from sds.instance.setting_names import is_a_name
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.replies import Unusable, is_not_found, login_worked
from sds.modules.bitwarden.sdk import Sdk, real_sdk

# Printable ASCII other than a space or a backslash.
ADDRESS_CHARACTERS: Final = re.compile(r"[!-\[\]-~]+")
LABEL: Final = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
HOST_NAME: Final = re.compile(rf"{LABEL}(?:\.{LABEL})*")
TOKEN: Final = "the Bitwarden access token"


class Account:
    __slots__ = (
        "client",
        "organization_id",
        "project_id",
        "ids",
        "_token",
        "_addresses",
        "_sdk",
        "_session",
        "_login_lock",
    )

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
        if not isinstance(client, Client):
            raise ValueError("a Bitwarden store serves one client")
        if not is_an_id(organization_id):
            raise ValueError("the organization's ID isn't a UUID in lowercase hex")
        if not is_an_id(project_id):
            raise ValueError("the project's ID isn't a UUID in lowercase hex")
        if not callable(getattr(token, "read", None)):
            raise ValueError("the access token isn't given as where it's placed, a source")
        self.client = client
        self.organization_id = organization_id
        self.project_id = project_id
        self.ids = _checked_map(ids)
        self._token = token
        self._addresses = (
            checked_address("the API server's address", api_url),
            checked_address("the identity server's address", identity_url),
        )
        self._sdk = sdk
        self._session: Sdk | None = None
        self._login_lock = threading.Lock()

    def get(self, secret_id: str) -> object:
        """Bitwarden's reply for `secret_id`. Raises `NotThere` when Bitwarden says it doesn't
        hold it, and `Unusable` when the login or the read fails."""
        session = self._logged_in()
        try:
            return session.get(secret_id)
        except Exception as error:
            if is_not_found(error):
                raise NotThere from None
            # The SDK raises every other failure as a bare `Exception` that says what went wrong
            # only in its text, so a rate limit or a server error can't be told from a session
            # that's no good: each drops the session.
            self._drop(session)
            raise Unusable(f"Bitwarden's read raised {type(error).__name__}") from None

    def update(self, secret_id: str, key: str, value: SecretValue, note: str) -> object:
        """Bitwarden's reply to writing `value` into `secret_id`, with `key` and `note`, in SDS's
        own project for the client, the project the writer builds its account with. Raises
        `Unusable` when the login or the update fails.

        The project is always sent: an update with no project takes the secret out of its project
        (bitwarden/server, `SecretUpdateRequestModel.ToSecret` and `SecretRepository.UpdateAsync`).
        """
        # The server answers not found for a secret the token may read but not write
        # (bitwarden/server, `SecretsController.UpdateSecretAsync`).
        not_found = (
            "Bitwarden answered the write with not found: "
            "the secret is gone or the token may not write it"
        )
        return self._sent(
            "write",
            lambda session: session.update(
                self.organization_id, secret_id, key, value.reveal(), note, self._project()
            ),
            not_found,
        )

    def identifiers(self) -> object:
        """Bitwarden's reply listing the ID, key, and projects of each of the organization's
        secrets that the token can read. Never a value. Raises `Unusable` when the login or the
        list fails."""
        return self._sent("list", lambda session: session.list_secrets(self.organization_id))

    def create(self, key: str, value: SecretValue) -> object:
        """Bitwarden's reply to making a secret holding `value`, with `key` and no note, in the
        account's project. Raises `Unusable` when the login or the create fails."""
        return self._sent(
            "create",
            lambda session: session.create(
                self.organization_id, key, value.reveal(), "", self._project()
            ),
        )

    def delete(self, secret_id: str) -> object:
        """Bitwarden's reply to deleting the one secret `secret_id`. Raises `Unusable` when the
        login or the delete fails."""
        return self._sent("delete", lambda session: session.delete([secret_id]))

    def reason(self, unusable: Unusable) -> str:
        """`unusable`'s text as an answer's reason. It names what's wrong and never a field's
        text; any text of a secret's shape is replaced by its kind all the same."""
        return redacted(str(unusable))

    def _project(self) -> list[UUID]:
        return [UUID(self.project_id)]

    def _sent(
        self, what: str, call: Callable[[Sdk], object], not_found: str | None = None
    ) -> object:
        """`call`'s reply, made once with the logged-in session. Raises `Unusable` naming `what`
        when it fails; Bitwarden's 404 keeps the session, and any other failure drops it."""
        session = self._logged_in()
        try:
            return call(session)
        except Exception as error:
            if is_not_found(error):
                raise Unusable(
                    not_found or f"Bitwarden answered the {what} with not found"
                ) from None
            # As for `get`, a failure the SDK raises as a bare `Exception` drops the session.
            self._drop(session)
            raise Unusable(f"Bitwarden's {what} raised {type(error).__name__}") from None

    def _logged_in(self) -> Sdk:
        with self._login_lock:
            if self._session is None:
                self._session = self._login()
            return self._session

    def _drop(self, session: Sdk) -> None:
        """Drops `session` only while it's still the account's, so a late failure from an older
        session leaves a newer one."""
        with self._login_lock:
            if self._session is session:
                self._session = None

    def _login(self) -> Sdk:
        token = read_placed(self._token, TOKEN, BWS_ACCESS_TOKEN)
        if isinstance(token, str):
            raise Unusable(token)
        try:
            sdk = self._sdk(*self._addresses)
        except Exception as error:
            raise Unusable(f"the SDK couldn't be built: {type(error).__name__}") from None
        try:
            reply = sdk.login(token.reveal())
        except Exception as error:
            raise Unusable(f"Bitwarden's login raised {type(error).__name__}") from None
        if not login_worked(reply):
            raise Unusable("Bitwarden's login reply wasn't a login that worked")
        return sdk

    def __repr__(self) -> str:
        return f"Account(client={self.client.name!r})"

    __str__ = __repr__


class NotThere(Exception):
    """Bitwarden said it holds no secret with the ID."""


def is_an_id(text: object) -> bool:
    return isinstance(text, str) and UUID_HEX.fullmatch(text) is not None


def _checked_map(ids: object) -> Mapping[str, str]:
    if not isinstance(ids, Mapping):
        raise ValueError("the map from names to Bitwarden IDs isn't a mapping")
    copied = dict(ids)
    for name, secret_id in copied.items():
        if not is_a_name(name):
            raise ValueError("a name in the map isn't a secret's name")
        if not is_an_id(secret_id):
            raise ValueError(f"the Bitwarden ID for {name} isn't a UUID in lowercase hex")
    return MappingProxyType(copied)


def checked_address(part: str, address: object) -> str:
    """`address`, when an account can use it; or a `ValueError` that names `part` and no value."""
    if not isinstance(address, str):
        raise ValueError(f"{part} isn't text")
    if ADDRESS_CHARACTERS.fullmatch(address) is None:
        raise ValueError(f"{part} holds a space, a control character, or a backslash")
    try:
        parts = urlsplit(address)
        # Reading the port raises ValueError when it isn't a number.
        _ = parts.port
    except ValueError:
        raise ValueError(f"{part} isn't an address") from None
    if parts.scheme != "https" or HOST_NAME.fullmatch(parts.hostname or "") is None:
        raise ValueError(f"{part} isn't https:// with a host name")
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment:
        raise ValueError(f"{part} holds a user, a query, or a fragment")
    return address
