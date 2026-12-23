"""The secret inventory: the instance's secrets, what uses each, and where each one's value is
written (the model's "Secrets"; build quality 1). Each secret's name is declared here once, and
code that asks the secret store for one imports its name from here.

An entry holds names and never a value (rule 23). Its kind is one of the four in the model's table.
A secret the store reads by name has its Bitwarden ID in the instance's settings; one the store
makes for one work has its ID in that work's record; one the landlord places when it creates the
instance is read from its placed file and has no ID there.
`sds.checks.secret_names_check` checks that every name the code asks the store for is here and that
every entry is used, and `sds.identity_and_secrets.secret_ids` checks the settings' map of IDs.
"""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final

from sds.change_manager.places import CREDENTIAL_FILE
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE


class Kind(Enum):
    """Who can create and rotate a secret, as the model's "Secrets" table puts it."""

    SDS_MAKES = "a secret SDS makes for itself"
    LANDLORD_CREDENTIAL = "an instance's credential at the landlord"
    APP_WARDENS = "App Wardens' secret at a vendor"
    CLIENTS = "a client's secret at the client's vendor"


class Reached(Enum):
    BY_NAME = "the secret store reads it by name; the instance's settings give its Bitwarden ID"
    TEMPORARY = "the secret store makes it for one work; that work's record keeps its ID"
    PLACED = "the landlord places it as a file when it creates the instance (D-168)"


@dataclass(frozen=True)
class Placed:
    """A file in a container that the landlord places a secret's value in (D-168)."""

    container: str
    path: Path


@dataclass(frozen=True)
class Secret:
    """One secret: its name, its kind, how the instance reaches it, the modules that use it, and
    where its value is written for something to use, if anywhere."""

    name: str
    kind: Kind
    reached: Reached
    used_by: tuple[str, ...]
    destinations: tuple[Placed, ...] = ()


RECORD_PASSWORD: Final = "record_password"
ALERT_HUB_TOKEN: Final = "alert_hub_token"
CHANGE_MANAGER_CREDENTIAL: Final = "change_manager_credential"
CHANGE_MANAGER_CREDENTIAL_KEPT: Final = "change_manager_credential_kept"
MODEL_SECRET: Final = "model_secret"
BITWARDEN_TOKEN: Final = "bitwarden_token"
LANDLORD_CREDENTIAL: Final = "landlord_credential"

INSTANCE_SECRETS: Final = "sds.instance.instance_secrets"
INSTANCES_CONTAINER: Final = "the instance's container"

INVENTORY: Final = (
    Secret(RECORD_PASSWORD, Kind.SDS_MAKES, Reached.BY_NAME, (INSTANCE_SECRETS,)),
    Secret(ALERT_HUB_TOKEN, Kind.APP_WARDENS, Reached.BY_NAME, (INSTANCE_SECRETS,)),
    Secret(
        CHANGE_MANAGER_CREDENTIAL,
        Kind.SDS_MAKES,
        Reached.BY_NAME,
        (
            INSTANCE_SECRETS,
            "sds.identity_and_secrets.rotation",
            "sds.identity_and_secrets.put_back",
            "sds.change_manager.run",
        ),
        (Placed("Change Manager's container", CREDENTIAL_FILE),),
    ),
    Secret(
        CHANGE_MANAGER_CREDENTIAL_KEPT,
        Kind.SDS_MAKES,
        Reached.TEMPORARY,
        ("sds.identity_and_secrets.rotation",),
    ),
    Secret(
        MODEL_SECRET,
        Kind.CLIENTS,
        Reached.BY_NAME,
        ("sds.identity_and_secrets.model_secret", "sds.intake.client_ages_lane"),
    ),
    Secret(
        BITWARDEN_TOKEN,
        Kind.APP_WARDENS,
        Reached.PLACED,
        ("sds.modules.bitwarden.account",),
        (Placed(INSTANCES_CONTAINER, BITWARDEN_TOKEN_FILE),),
    ),
    Secret(
        LANDLORD_CREDENTIAL,
        Kind.LANDLORD_CREDENTIAL,
        Reached.PLACED,
        ("sds.identity_and_secrets.landlord",),
        (Placed(INSTANCES_CONTAINER, LANDLORD_CREDENTIAL_FILE),),
    ),
)

# Each client's secret at the client's own vendors, in the client's other project: every entry of
# `Kind.CLIENTS`, written out so that the secret names check can follow it. SDS doesn't rotate one;
# it tracks each one's age, and raises it to the Warden at SDS's own rotation age.
CLIENTS_SECRETS: Final = (MODEL_SECRET,)
