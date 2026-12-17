"""The settings that say where the instance's record, alert-hub, and the landlord are, which
client it serves, and where Change Manager's credential is (rules 14, 20, and 32; D-104, D-130).

A secret holds only its value. So the record's host, port, database, and two roles are settings,
and the running role's password is a secret, named by its Bitwarden ID; alert-hub's host is a
setting, and its token a secret, named the same way, as is Change Manager's credential. The owner
role is read only by the command that applies the migrations, whose password comes on its standard
input. The three secrets are in SDS's own project for the client, which the Bitwarden adapter's
settings name. The landlord's host is a setting, and its credential is placed in the container
(D-168), never a setting. None has a default (rule 20). `check_the_hosts` runs at
the instance's start: alert-hub's host and the landlord's must each be a lowercase DNS name, as the
outbound guard takes it.
"""

from typing import Final

from sds.identity_and_secrets.outbound import HOST
from sds.instance.kinds import BitwardenId, BoundedName, WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError

CLIENT_NAME: Final = BoundedName(
    name="client_name",
    meaning="The name of the client this instance serves, as its secret store knows it.",
    longest=100,
)
RECORD_HOST: Final = BoundedName(
    name="record_host",
    meaning="The host of the record's PostgreSQL server.",
    longest=253,
)
RECORD_PORT: Final = WholeNumber(
    name="record_port",
    meaning="The port of the record's PostgreSQL server.",
    lowest=1,
    highest=65535,
    zero_allowed=False,
)
RECORD_DATABASE: Final = BoundedName(
    name="record_database",
    meaning="The name of the record's database.",
    longest=63,
)
RECORD_ROLE: Final = BoundedName(
    name="record_role",
    meaning="The role the instance's running part connects to the record as.",
    longest=63,
)
RECORD_OWNER_ROLE: Final = BoundedName(
    name="record_owner_role",
    meaning=(
        "The role that owns the record's database, as which `sds-migrate-record` applies"
        " the migrations and grants. The running part never connects as it."
    ),
    longest=63,
)
RECORD_PASSWORD_SECRET: Final = BitwardenId(
    name="record_password_secret",
    meaning="The Bitwarden ID of the secret that holds the record role's password.",
)
ALERT_HUB_HOST: Final = BoundedName(
    name="alert_hub_host",
    meaning="The host of the alert-hub the instance sends its alerts to.",
    longest=253,
)
ALERT_HUB_TOKEN_SECRET: Final = BitwardenId(
    name="alert_hub_token_secret",
    meaning="The Bitwarden ID of the secret that holds the instance's alert-hub token.",
)
CHANGE_MANAGER_CREDENTIAL_SECRET: Final = BitwardenId(
    name="change_manager_credential_secret",
    meaning="The Bitwarden ID of the secret that holds Change Manager's credential for the paths.",
)
LANDLORD_HOST: Final = BoundedName(
    name="landlord_host",
    meaning="The host of the landlord, which the secret store module asks for the hosting's acts.",
    longest=253,
)

OUTSIDE_SETTINGS: Final = (
    CLIENT_NAME,
    RECORD_HOST,
    RECORD_PORT,
    RECORD_DATABASE,
    RECORD_ROLE,
    RECORD_OWNER_ROLE,
    RECORD_PASSWORD_SECRET,
    ALERT_HUB_HOST,
    ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    LANDLORD_HOST,
)


def check_the_hosts(settings: Settings) -> None:
    """Refuse alert-hub's or the landlord's host when it isn't a lowercase DNS name, naming each."""
    problems = tuple(
        f"{setting.name}: it isn't a lowercase DNS name"
        for setting in (ALERT_HUB_HOST, LANDLORD_HOST)
        if HOST.fullmatch(settings.value_of(setting)) is None
    )
    if problems:
        raise SettingsRefusedError(problems)
