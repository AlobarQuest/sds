"""The instance's own three secrets, read through its Bitwarden store (rules 12, 23; D-104, D-130),
and the store for the client's other project, where the model's credential is (D-170).

The store reads SDS's own project for the client, on the Bitwarden token the landlord placed
(D-168). It knows three names, each the secret inventory's, mapped to the Bitwarden ID its setting
gives (`sds.instance.secret_id_settings`): the record role's password, alert-hub's token, and Change
Manager's credential. A secret goes from the store to the
thing that uses it and is kept nowhere else (rule 23): `TokenAtEachSend` reads alert-hub's token at
each send and builds the sender for that send alone, `password_into` puts the record's password into
one connection's parameters as it's opened, and `change_managers_credential` reads Change Manager's
credential at the start, both of its values while a rotation of it hasn't ended, and keeps only
their fingerprints. None keeps a value, and no reason
here holds one.

A rotation of the secrets SDS rotates (`sds.identity_and_secrets.rotation`) writes through
`writer_for`, which writes those secrets alone, and keeps its temporary secrets through
`temporaries_for`: each rotated secret's temporary, and the copy of its old value a swap keeps
(`KEPT`), whose IDs the work's record keeps, never the settings. Both are on SDS's own project for
the client, on the same token as the store.

`ages_for` reads when each secret SDS rotates, and alert-hub's token, last changed, in SDS's own
project for the client, and `client_ages_for` when each of the client's own secrets did, in the
client's other project. Each reads a date and never a value."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, Final

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import (
    AGES_RAISED,
    ALERT_HUB_TOKEN,
    CHANGE_MANAGER_CREDENTIAL,
    CLIENTS_SECRETS,
    KEPT,
    RECORD_PASSWORD,
    RECORD_PASSWORD_KEPT,
    ROTATED,
)
from sds.identity_and_secrets.model_secret import MODEL_SECRET
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.rotation_listing import ReadsWorks, listed_by_the_record
from sds.identity_and_secrets.store import Read, StoreAnswer, read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.outside_settings import CLIENT_NAME
from sds.instance.secret_id_settings import secret_ids_of
from sds.instance.settings import Settings
from sds.members_and_directives.people import Client
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.modules.alert_hub.sender import AlertSender
from sds.modules.bitwarden.ages import BitwardenAges
from sds.modules.bitwarden.sdk import Sdk, real_sdk
from sds.modules.bitwarden.settings import (
    API_SERVER,
    CLIENT_PROJECT,
    IDENTITY_SERVER,
    ORGANIZATION,
    SDS_PROJECT,
    TIME_LIMIT,
)
from sds.modules.bitwarden.store import BitwardenStore
from sds.modules.bitwarden.temporary import BitwardenTemporarySecrets
from sds.modules.bitwarden.writer import BitwardenWriter

# The instance reads no client's identification; a `Client` needs one, so it says where it's from.
IDENTIFICATION: Final = "the instance's settings"
# The secrets whose ages are read in SDS's own project for the client.
OWN_AGES: Final = (*ROTATED, *(each for each in AGES_RAISED if each not in CLIENTS_SECRETS))
# The secrets the store reads by name in SDS's own project for the client.
SDS_SECRETS: Final = (RECORD_PASSWORD, ALERT_HUB_TOKEN, CHANGE_MANAGER_CREDENTIAL)


class RecordPasswordUnreadError(Exception):
    """The record's password couldn't be read from the store. The message names why, never a
    value."""


def client_of(settings: Settings) -> Client:
    return Client(name=settings.value_of(CLIENT_NAME), identification=IDENTIFICATION)


def sdk_for(settings: Settings) -> Callable[[str, str], Sdk]:
    """What builds Bitwarden's real SDK, each call stopped at the time limit the settings give."""
    return partial(real_sdk, time_limit=settings.value_of(TIME_LIMIT))


def store_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenStore:
    """The store for SDS's own project for the client, on the Bitwarden token placed at
    `token_file`, read at each login. Building it reaches nothing."""
    return BitwardenStore(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(SDS_PROJECT),
        secret_ids_of(settings, SDS_SECRETS),
        PlacedFile(token_file),
        settings.value_of(API_SERVER),
        settings.value_of(IDENTITY_SERVER),
        sdk,
    )


def writer_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenWriter:
    """The writer for the secrets SDS rotates, in SDS's own project for the client, on the same
    token as `store_for`'s. It writes no other secret. Building it reaches nothing."""
    return BitwardenWriter(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(SDS_PROJECT),
        secret_ids_of(settings, tuple(ROTATED)),
        frozenset(ROTATED),
        PlacedFile(token_file),
        settings.value_of(API_SERVER),
        settings.value_of(IDENTITY_SERVER),
        sdk,
    )


def temporaries_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenTemporarySecrets:
    """A rotation's temporary secrets in SDS's own project for the client, on the same token as
    `store_for`'s: one for each secret SDS rotates, and one for each copy a swap keeps. It knows
    every secret the store reads there by its ID, so none is taken for a temporary. Building it
    reaches nothing."""
    return BitwardenTemporarySecrets(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(SDS_PROJECT),
        secret_ids_of(settings, SDS_SECRETS),
        frozenset(ROTATED),
        PlacedFile(token_file),
        settings.value_of(API_SERVER),
        settings.value_of(IDENTITY_SERVER),
        sdk,
        copies=KEPT,
    )


def ages_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenAges:
    """When each secret in SDS's own project for the client whose age is watched last changed, on
    the same token as `store_for`'s (house rule 2). Building it reaches nothing."""
    return BitwardenAges(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(SDS_PROJECT),
        secret_ids_of(settings, OWN_AGES),
        PlacedFile(token_file),
        settings.value_of(API_SERVER),
        settings.value_of(IDENTITY_SERVER),
        sdk,
    )


def client_ages_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenAges:
    """When each of the client's own secrets last changed, in the client's other project, which
    the instance's token only reads, on the same token as `store_for`'s. Building it reaches
    nothing."""
    return BitwardenAges(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(CLIENT_PROJECT),
        secret_ids_of(settings, CLIENTS_SECRETS),
        PlacedFile(token_file),
        settings.value_of(API_SERVER),
        settings.value_of(IDENTITY_SERVER),
        sdk,
    )


def client_store_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenStore:
    """The store for the client's other project, which the instance's access token only reads. It
    knows one name, the model's credential (D-170). Building it reaches nothing."""
    return BitwardenStore(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(CLIENT_PROJECT),
        secret_ids_of(settings, (MODEL_SECRET,)),
        PlacedFile(token_file),
        settings.value_of(API_SERVER),
        settings.value_of(IDENTITY_SERVER),
        sdk,
    )


def _why(answer: StoreAnswer) -> str:
    return answer.reason if answer.answer is Read.COULDNT_CHECK else answer.answer.value


class TokenAtEachSend:
    """Meets `sds.instance.alarm.SendsAlerts`: each send reads alert-hub's token, then sends with
    an `AlertSender` built for it. A token that can't be read is couldn't send, and nothing is
    sent."""

    def __init__(
        self, store: BitwardenStore, client: Client, host: str, outbound: Outbound, timeout: float
    ) -> None:
        self._store = store
        self._client = client
        self._host = host
        self._outbound = outbound
        self._timeout = timeout

    def send(self, alert: Alert) -> SendAnswer:
        token = read(self._store, self._client, ALERT_HUB_TOKEN)
        if token.answer is not Read.THE_VALUE or token.value is None:
            reason = f"alert-hub's token couldn't be read: {_why(token)}"
            return SendAnswer(Send.COULDNT_SEND, reason=reason)
        sender = AlertSender(self._host, token.value, self._outbound, timeout=self._timeout)
        return sender.send(alert)


def password_into(store: BitwardenStore, client: Client, parameters: dict[str, Any]) -> None:
    """Put the record's password into one connection's `parameters`, or raise
    `RecordPasswordUnreadError`, which names why and never the value."""
    password = read(store, client, RECORD_PASSWORD)
    if password.answer is not Read.THE_VALUE or password.value is None:
        raise RecordPasswordUnreadError(f"the record's password couldn't be read: {_why(password)}")
    parameters["password"] = password.value.reveal()


def set_aside_for_the_record(
    temporaries: BitwardenTemporarySecrets,
) -> tuple[SecretValue, ...] | None:
    """The values a rotation of the record's password has set aside, in its temporary secret and in
    the old value's copy, or None when the store couldn't check. They're found with no record."""
    found: list[SecretValue] = []
    for name in (RECORD_PASSWORD, RECORD_PASSWORD_KEPT):
        held = temporaries.set_aside(name)
        if held is None:
            return None
        found += held
    return tuple(found)


def change_managers_credential(
    works: ReadsWorks, store: BitwardenStore, temporaries: BitwardenTemporarySecrets
) -> ChangeManagerCredential:
    """Change Manager's credential, listed by its fingerprint: one, or both of a rotation's while
    the record holds one that hasn't ended (`rotation_listing`). `CredentialUnreadError` when the
    record or the store can't be read. No value is kept."""
    return ChangeManagerCredential(listed_by_the_record(works, store, temporaries))
