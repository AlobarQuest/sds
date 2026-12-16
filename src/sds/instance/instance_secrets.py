"""The instance's own two secrets, read through its Bitwarden store (rules 12, 23; D-104, D-130),
and the store for the client's other project, where the model's credential is (D-170).

The store reads SDS's own project for the client, on the Bitwarden token the landlord placed
(D-168). It knows two names, each mapped to the Bitwarden ID its setting gives: the record role's
password and alert-hub's token. A secret goes from the store to the thing that uses it and is kept
nowhere else (rule 23): `TokenAtEachSend` reads alert-hub's token at each send and builds the
sender for that send alone, and `password_into` puts the record's password into one connection's
parameters as it's opened. Neither keeps the value, and no reason here holds one.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

from sds.identity_and_secrets.model_secret import MODEL_SECRET
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read, StoreAnswer, read
from sds.instance.outside_settings import (
    ALERT_HUB_TOKEN_SECRET,
    CLIENT_NAME,
    RECORD_PASSWORD_SECRET,
)
from sds.instance.run_settings import MODEL_SECRET as MODEL_SECRET_ID
from sds.instance.settings import Settings
from sds.members_and_directives.people import Client
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.modules.alert_hub.sender import AlertSender
from sds.modules.bitwarden.sdk import Sdk, real_sdk
from sds.modules.bitwarden.settings import (
    API_SERVER,
    CLIENT_PROJECT,
    IDENTITY_SERVER,
    ORGANIZATION,
    SDS_PROJECT,
)
from sds.modules.bitwarden.store import BitwardenStore

RECORD_PASSWORD: Final = "record_password"
ALERT_HUB_TOKEN: Final = "alert_hub_token"
# The instance reads no client's identification; a `Client` needs one, so it says where it's from.
IDENTIFICATION: Final = "the instance's settings"


class RecordPasswordUnreadError(Exception):
    """The record's password couldn't be read from the store. The message names why, never a
    value."""


def client_of(settings: Settings) -> Client:
    return Client(name=settings.value_of(CLIENT_NAME), identification=IDENTIFICATION)


def store_for(
    settings: Settings, token_file: Path, sdk: Callable[[str, str], Sdk] = real_sdk
) -> BitwardenStore:
    """The store for SDS's own project for the client, on the Bitwarden token placed at
    `token_file`, read at each login. Building it reaches nothing."""
    return BitwardenStore(
        client_of(settings),
        settings.value_of(ORGANIZATION),
        settings.value_of(SDS_PROJECT),
        {
            RECORD_PASSWORD: settings.value_of(RECORD_PASSWORD_SECRET),
            ALERT_HUB_TOKEN: settings.value_of(ALERT_HUB_TOKEN_SECRET),
        },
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
        {MODEL_SECRET: settings.value_of(MODEL_SECRET_ID)},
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
