"""One client's secret store at Bitwarden, read only (rules 12, 13, 23, 25, and 30).

A `BitwardenStore` is a `SecretStore`: `read` asks it for a secret by the name the code uses, and
it asks Bitwarden for the ID its map gives that name, and for nothing else. It holds the client's
access token, which goes only into the SDK's login. It logs in at the first read that needs
Bitwarden and keeps that session until a read with it fails, when the next read logs in again; a
late failure from an older session leaves a newer one. A login or a read is made once per read,
and couldn't check if it fails. Reads at once share one login.

A reply is used only for the secret asked for, in the client's organization and in the client's
project. Every client's project is in one organization, so the project is what keeps one client's
store from reading another client's secret (rule 12).

Every part is checked when the store is built, and a bad one is refused by naming the part, never
its value: IDs are UUIDs in lowercase hex, names pass `is_a_name`, and addresses are `https://`
with a host name and nothing that can hold a credential or change what's asked: no user, query,
or fragment, and no space, control character, or backslash, which a URL parser drops or reads
another way.
"""

import re
import threading
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final
from urllib.parse import urlsplit

from sds.identity_and_secrets.store import Read, StoreAnswer
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.instance.setting_names import is_a_name
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.replies import Unusable, is_not_found, login_worked, value_in
from sds.modules.bitwarden.sdk import Sdk, real_sdk
from sds.modules.uuids import UUID_HEX

# Printable ASCII other than a space or a backslash.
ADDRESS_CHARACTERS: Final = re.compile(r"[!-\[\]-~]+")
LABEL: Final = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
HOST_NAME: Final = re.compile(rf"{LABEL}(?:\.{LABEL})*")


class BitwardenStore:
    __slots__ = (
        "client",
        "_organization_id",
        "_project_id",
        "_ids",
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
        token: SecretValue,
        api_url: str,
        identity_url: str,
        sdk: Callable[[str, str], Sdk] = real_sdk,
    ) -> None:
        if not isinstance(client, Client):
            raise ValueError("a Bitwarden store serves one client")
        if not _is_an_id(organization_id):
            raise ValueError("the organization's ID isn't a UUID in lowercase hex")
        if not _is_an_id(project_id):
            raise ValueError("the project's ID isn't a UUID in lowercase hex")
        if not isinstance(token, SecretValue):
            raise ValueError("the access token isn't a secret's value")
        self.client = client
        self._organization_id = organization_id
        self._project_id = project_id
        self._ids = _checked_map(ids)
        self._token = token
        self._addresses = (
            _checked_address("the API server's address", api_url),
            _checked_address("the identity server's address", identity_url),
        )
        self._sdk = sdk
        self._session: Sdk | None = None
        self._login_lock = threading.Lock()

    def look_up(self, name: str) -> StoreAnswer:
        secret_id = self._ids.get(name)
        if secret_id is None:
            return StoreAnswer(name, Read.NOT_THERE)
        try:
            reply = self._read(secret_id)
            value = value_in(reply, secret_id, self._organization_id, self._project_id)
        except _NotThere:
            return StoreAnswer(name, Read.NOT_THERE)
        except Unusable as unusable:
            # Not swallowed: a failed or unusable call is couldn't check, the third answer, with
            # its reason. Nothing here logs.
            reason = scrub(str(unusable), [self._token])
            return StoreAnswer(name, Read.COULDNT_CHECK, reason=reason)
        return StoreAnswer(name, Read.THE_VALUE, value=SecretValue(value))

    def _read(self, secret_id: str) -> object:
        """Bitwarden's reply for `secret_id`. Raises `_NotThere` when Bitwarden says it doesn't
        hold it.

        An SDK error's text can hold what was sent, so a reason names only the error's type.
        """
        session = self._logged_in()
        try:
            return session.get(secret_id)
        except Exception as error:
            if is_not_found(error):
                raise _NotThere from None
            # The SDK raises every other failure as a bare `Exception` that says what went wrong
            # only in its text, so a rate limit or a server error can't be told from a session
            # that's no good: each drops the session.
            self._drop(session)
            raise Unusable(f"Bitwarden's read raised {type(error).__name__}") from None

    def _logged_in(self) -> Sdk:
        with self._login_lock:
            if self._session is None:
                self._session = self._login()
            return self._session

    def _drop(self, session: Sdk) -> None:
        """Drops `session` only while it's still the store's, so a late failure from an older
        session leaves a newer one."""
        with self._login_lock:
            if self._session is session:
                self._session = None

    def _login(self) -> Sdk:
        try:
            sdk = self._sdk(*self._addresses)
        except Exception as error:
            raise Unusable(f"the SDK couldn't be built: {type(error).__name__}") from None
        try:
            reply = sdk.login(self._token.reveal())
        except Exception as error:
            raise Unusable(f"Bitwarden's login raised {type(error).__name__}") from None
        if not login_worked(reply):
            raise Unusable("Bitwarden's login reply wasn't a login that worked")
        return sdk

    def __repr__(self) -> str:
        return f"BitwardenStore(client={self.client.name!r})"

    __str__ = __repr__


class _NotThere(Exception):
    """Bitwarden said it holds no secret with the ID."""


def _is_an_id(text: object) -> bool:
    return isinstance(text, str) and UUID_HEX.fullmatch(text) is not None


def _checked_map(ids: object) -> Mapping[str, str]:
    if not isinstance(ids, Mapping):
        raise ValueError("the map from names to Bitwarden IDs isn't a mapping")
    copied = dict(ids)
    for name, secret_id in copied.items():
        if not is_a_name(name):
            raise ValueError("a name in the map isn't a secret's name")
        if not _is_an_id(secret_id):
            raise ValueError(f"the Bitwarden ID for {name} isn't a UUID in lowercase hex")
    return MappingProxyType(copied)


def _checked_address(part: str, address: object) -> str:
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
