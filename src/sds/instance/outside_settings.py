"""The settings that say where the instance's record and alert-hub are, and which client it serves
(rules 14, 20, and 32; D-104, D-130).

A secret holds only its value. So the record's host, port, database, and role are settings, and
its password is a secret, named by its Bitwarden ID; alert-hub's host is a setting, and its token
a secret, named the same way. Both secrets are in SDS's own project for the client, which the
Bitwarden adapter's settings name. None has a default (rule 20). `check_the_alert_hub_host` runs at
the instance's start: alert-hub's host must be a lowercase DNS name, as the outbound guard takes it.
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

OUTSIDE_SETTINGS: Final = (
    CLIENT_NAME,
    RECORD_HOST,
    RECORD_PORT,
    RECORD_DATABASE,
    RECORD_ROLE,
    RECORD_PASSWORD_SECRET,
    ALERT_HUB_HOST,
    ALERT_HUB_TOKEN_SECRET,
)


def check_the_alert_hub_host(settings: Settings) -> None:
    """Refuse an alert-hub host that isn't a lowercase DNS name, naming the setting."""
    if HOST.fullmatch(settings.value_of(ALERT_HUB_HOST)) is None:
        raise SettingsRefusedError((f"{ALERT_HUB_HOST.name}: it isn't a lowercase DNS name",))
