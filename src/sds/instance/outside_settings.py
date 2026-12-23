"""The settings that say where the instance's record, alert-hub, and the landlord are, which
client it serves, and where Change Manager's credential is (rules 14, 20, and 32; D-104, D-130),
and Change Manager's container and host, which a rotation of its credential places the new value in
and reads Change Manager's health at (house rule 2). Two more say how long connecting to the record
and one statement on it may take (rule 21).

A secret holds only its value. So the record's host, port, database, and two roles are settings,
and the running role's password is a secret, named by its Bitwarden ID; alert-hub's host is a
setting, and its token a secret, named the same way, as is Change Manager's credential. The owner
role is read only by the command that applies the migrations, whose password comes on its standard
input. The three secrets are in SDS's own project for the client, which the Bitwarden adapter's
settings name. The landlord's host is a setting, and its credential is placed in the container
(D-168), never a setting. The landlord has no public address, so its host is its container's name on
the landlord's network, and the one private host of the instance's outbound guard
(`the_landlords_host`). None has a default (rule 20). `check_the_hosts` runs at the instance's
start: alert-hub's host and Change Manager's must each be a lowercase DNS name, as the outbound
guard takes it. `check_the_container` runs there too: Change Manager's container must be a name the
landlord gives a container, as its place ask takes it.
"""

from typing import Final

from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.outbound import HOST
from sds.identity_and_secrets.private_hosts import Private, PrivateHost
from sds.instance.kinds import BitwardenId, BoundedName, PrivateName, WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.record.engine import DEFAULT_CONNECT_LIMIT, DEFAULT_STATEMENT_LIMIT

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
# The database driver takes no connect limit below two seconds.
RECORD_CONNECT_TIME_LIMIT: Final = WholeNumber(
    name="record_connect_time_limit",
    meaning=(
        "The seconds connecting to the record's database may take, for each address its host"
        " has. The default is"
        f" {DEFAULT_CONNECT_LIMIT}."
    ),
    lowest=2,
    highest=60,
    zero_allowed=False,
)
RECORD_STATEMENT_TIME_LIMIT: Final = WholeNumber(
    name="record_statement_time_limit",
    meaning=(
        "The seconds one statement on the record may take, a wait for a lock included, before the"
        f" database stops it. The default is {DEFAULT_STATEMENT_LIMIT}. The command that applies"
        " the migrations has its own."
    ),
    lowest=1,
    highest=300,
    zero_allowed=False,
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
LANDLORD_HOST: Final = PrivateName(
    name="landlord_host",
    meaning=(
        "The container's name of the landlord, on the network it shares with the instances, which"
        " the secret store module asks for the hosting's acts."
    ),
)
CHANGE_MANAGER_CONTAINER: Final = BoundedName(
    name="change_manager_container",
    meaning=(
        "The landlord's name for Change Manager's container, which a rotation places Change"
        " Manager's new credential in."
    ),
    longest=63,
)
CHANGE_MANAGER_HOST: Final = BoundedName(
    name="change_manager_host",
    meaning=(
        "The host of Change Manager, whose health and check of its credential a rotation of "
        "that credential reads."
    ),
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
    RECORD_CONNECT_TIME_LIMIT,
    RECORD_STATEMENT_TIME_LIMIT,
    ALERT_HUB_HOST,
    ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    LANDLORD_HOST,
    CHANGE_MANAGER_CONTAINER,
    CHANGE_MANAGER_HOST,
)


def check_the_hosts(settings: Settings) -> None:
    """Refuse alert-hub's or Change Manager's host when it isn't a lowercase DNS name, naming
    each."""
    problems = tuple(
        f"{setting.name}: it isn't a lowercase DNS name"
        for setting in (ALERT_HUB_HOST, CHANGE_MANAGER_HOST)
        if HOST.fullmatch(settings.value_of(setting)) is None
    )
    if problems:
        raise SettingsRefusedError(problems)


def the_landlords_host(settings: Settings) -> PrivateHost:
    """The one host an instance calls over plain HTTP."""
    return PrivateHost(Private.LANDLORD, settings.value_of(LANDLORD_HOST))


def check_the_container(settings: Settings) -> None:
    """Refuse Change Manager's container when it isn't a name the landlord gives a container."""
    if not is_a_name(settings.value_of(CHANGE_MANAGER_CONTAINER)):
        problem = f"{CHANGE_MANAGER_CONTAINER.name}: it isn't a name the landlord gives a container"
        raise SettingsRefusedError((problem,))
