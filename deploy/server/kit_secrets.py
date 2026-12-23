"""The secrets the kit places or uses, read from Bitwarden by their IDs (rule 23). It mints and
stores none: one that isn't there is a person's step, named. The kit's own Bitwarden token is a file
a person places on the server for root alone, and only reads the two projects."""

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final

from kit_run import a_persons_step, couldnt_check, failed
from kit_settings import KitSettings

from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read, read
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.sdk import Sdk, real_sdk
from sds.modules.bitwarden.store import BitwardenStore

IN_THE_LANDLORDS_PROJECT: Final = ("coolify_token", "github_app_key", "instance_token")
PASSWORDS: Final = ("record_owner_password", "record_password")
# What a password may hold: psql takes each whole, with nothing to quote.
PASSWORD: Final = re.compile(r"[A-Za-z0-9]{20,200}")
IDENTIFICATION: Final = "the kit's settings"


def read_secrets(
    settings: KitSettings, sdk: Callable[[str, str], Sdk] = real_sdk
) -> Mapping[str, SecretValue]:
    """Each secret's value by the kit's name for it, or `StopRun`."""
    token_file: Path = settings.secrets["kit_token_file"]
    token = PlacedFile(token_file)
    if token.read().answer is not Read.THE_VALUE:
        raise a_persons_step(
            "the kit's Bitwarden token isn't there as a file only root can read",
            f"place it at {token_file}, owned by root, mode 0400, with no line end",
        )
    instance = settings.instance
    ids = {name: settings.secrets[name] for name in IN_THE_LANDLORDS_PROJECT}
    clients = {
        "record_owner_password": settings.secrets["record_owner_password"],
        "record_password": instance["record_password_secret"],
        "change_manager_credential": instance["change_manager_credential_secret"],
    }
    client = Client(settings.name, IDENTIFICATION)
    held: dict[str, SecretValue] = {}
    for project, wanted in (
        (settings.secrets["landlord_project"], ids),
        (instance["bitwarden_sds_project"], clients),
    ):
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
        if PASSWORD.fullmatch(held[name].reveal()) is None:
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
