"""The secrets the kit places or uses, read from Bitwarden by their IDs (rule 23). It mints and
stores none: one that isn't there is a person's step, named. The kit's own Bitwarden token is a file
a person places on the server for root alone, and only reads the two projects.

`PlacedSecret` is a file made of one or two of them, for one container; the kit and the put-back
pass place the same ones."""

import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from kit_backups import CLIENT, credentials_file
from kit_derived import COOLIFY_TOKEN, GITHUB_APP_KEY
from kit_run import a_persons_step, couldnt_check, failed
from kit_settings import KitSettings

from sds.checks.secret_shapes import LANDLORD_CREDENTIAL
from sds.identity_and_secrets.heartbeat import ADDRESS
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read, read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.places import (
    BITWARDEN_TOKEN_FILE,
    HEARTBEAT_ADDRESS_FILE,
    LANDLORD_CREDENTIAL_FILE,
)
from sds.landlord.backup_settings import LANDLORD, STORAGE_CREDENTIAL
from sds.landlord.settings import DEFAULT_RELEASE_HEARTBEAT_FILE
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.sdk import Sdk, real_sdk
from sds.modules.bitwarden.store import BitwardenStore

# In the landlord's project, by the settings' own names. A client's instance can't read them there.
IN_THE_LANDLORDS_PROJECT: Final = (
    "coolify_token",
    "github_app_key",
    "instance_token",
    "landlord_heartbeat_address",
    "landlord_release_heartbeat_address",
    "instance_heartbeat_address",
    "landlord_credential",
)
PASSWORDS: Final = ("record_owner_password", "record_password")
# What a password may hold: psql takes each whole, with nothing to quote.
PASSWORD: Final = re.compile(r"[A-Za-z0-9]{20,200}")
IDENTIFICATION: Final = "the kit's settings"


@dataclass(frozen=True)
class PlacedSecret:
    """The file `file` under `/run/sds`, and the names of the secrets it's made of, joined by a
    colon. `shape` is what its reader takes, where that's known."""

    file: str
    names: tuple[str, ...]
    shape: re.Pattern[str] | None = None

    def text(self, held: Mapping[str, SecretValue]) -> str:
        text = ":".join(held[name].reveal() for name in self.names)
        if self.shape is not None and self.shape.fullmatch(text) is None:
            raise failed(f"the secret {' and '.join(self.names)} isn't of its shape")
        return text


INSTANCES_TOKEN: Final = PlacedSecret(BITWARDEN_TOKEN_FILE.name, ("instance_token",))
INSTANCES_CREDENTIAL: Final = PlacedSecret(
    LANDLORD_CREDENTIAL_FILE.name, ("landlord_credential",), LANDLORD_CREDENTIAL
)
INSTANCES_HEARTBEAT: Final = PlacedSecret(
    HEARTBEAT_ADDRESS_FILE.name, ("instance_heartbeat_address",), ADDRESS
)


def landlords(settings: KitSettings) -> list[PlacedSecret]:
    """Each file of the landlord's that the settings give an ID for."""
    heartbeat = PlacedSecret(HEARTBEAT_ADDRESS_FILE.name, ("landlord_heartbeat_address",), ADDRESS)
    releases = PlacedSecret(
        Path(DEFAULT_RELEASE_HEARTBEAT_FILE).name, ("landlord_release_heartbeat_address",), ADDRESS
    )
    every = [
        PlacedSecret(GITHUB_APP_KEY, ("github_app_key",)),
        PlacedSecret(COOLIFY_TOKEN, ("coolify_token",)),
        heartbeat,
        releases,
        *(
            PlacedSecret(credentials_file(whose, settings.name), _halves(whose), STORAGE_CREDENTIAL)
            for whose in (CLIENT, LANDLORD)
        ),
    ]
    return [each for each in every if is_given(settings, each)]


def is_given(settings: KitSettings, placed: PlacedSecret) -> bool:
    return set(placed.names) <= secret_homes(settings).keys()


def _halves(whose: str) -> tuple[str, str]:
    return f"{whose}_bucket_access_key_id", f"{whose}_bucket_secret_access_key"


def secret_homes(settings: KitSettings) -> dict[str, tuple[str, str]]:
    """Each secret the settings give, by the kit's name for it: its project and its ID."""
    given, instance = settings.secrets, settings.instance
    landlords_project = given["landlord_project"]
    clients_project = instance["bitwarden_sds_project"]
    homes = {
        name: (landlords_project, given[name]) for name in IN_THE_LANDLORDS_PROJECT if name in given
    }
    for whose, place in settings.backups.items():
        for name, secret_id in zip(
            _halves(whose), (place.access_key_id, place.secret_access_key), strict=True
        ):
            if secret_id is not None:
                homes[name] = (landlords_project, secret_id)
    return homes | {
        "record_owner_password": (clients_project, given["record_owner_password"]),
        "record_password": (clients_project, instance["record_password_secret"]),
        "change_manager_credential": (
            clients_project,
            instance["change_manager_credential_secret"],
        ),
    }


def read_secrets(
    settings: KitSettings, names: Collection[str], sdk: Callable[[str, str], Sdk] = real_sdk
) -> Mapping[str, SecretValue]:
    """The value of each of `names`, by the kit's name for it, or `StopRun`. No other is read."""
    token_file: Path = settings.secrets["kit_token_file"]
    token = PlacedFile(token_file)
    if token.read().answer is not Read.THE_VALUE:
        raise a_persons_step(
            "the kit's Bitwarden token isn't there as a file only root can read",
            f"place it at {token_file}, owned by root, mode 0400, with no line end",
        )
    instance = settings.instance
    client = Client(settings.name, IDENTIFICATION)
    homes = secret_homes(settings)
    held: dict[str, SecretValue] = {}
    for project in dict.fromkeys(homes[name][0] for name in names):
        wanted = {name: homes[name][1] for name in names if homes[name][0] == project}
        store = BitwardenStore(
            client,
            instance["bitwarden_organization"],
            project,
            wanted,
            token,
            instance["bitwarden_api_server"],
            instance["bitwarden_identity_server"],
            sdk,
        )
        held |= {name: _value(store, client, name) for name in wanted}
    for name in PASSWORDS:
        if name in held and PASSWORD.fullmatch(held[name].reveal()) is None:
            raise failed(f"the secret {name} isn't 20 to 200 letters and digits")
    return held


def _value(store: BitwardenStore, client: Client, name: str) -> SecretValue:
    found = read(store, client, name)
    if found.answer is Read.NOT_THERE:
        raise a_persons_step(
            f"Bitwarden doesn't give the secret {name}",
            f"store {name} at the ID the settings give, and let the kit's token read it",
        )
    if found.value is None:
        raise couldnt_check(f"the secret {name} couldn't be read: {found.reason}")
    return found.value
