"""The Bitwarden adapter's settings (rules 12, 14, 20, and 32).

Each client has two projects and one machine account in the Warden's organization at Bitwarden.
Five settings say where: the organization, SDS's own project for the client, the client's other
project, and Bitwarden's API and identity servers. The sixth is how long one call may take. The
three IDs are `BitwardenId`s, so a wrong one refuses when the settings are read, naming the setting.
The access token isn't a setting.

SDS's own secrets and a client's other secrets are never in the same project, so
`check_the_projects_differ` refuses the two project settings when they're equal, naming both and
no value. The instance's start read, `read_the_instances_settings` in
`sds.instance.the_instances_settings`, runs it. Building the store, the writer, and the temporary
secrets' part from these settings is the wiring piece's: nothing here builds a part.
"""

from typing import Final

from sds.instance.kinds import BitwardenId, HttpsAddress, WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.modules.bitwarden.sdk import DEFAULT_TIME_LIMIT

ORGANIZATION: Final = BitwardenId(
    name="bitwarden_organization",
    meaning="The Warden's organization at Bitwarden, where the client's two projects are.",
)
SDS_PROJECT: Final = BitwardenId(
    name="bitwarden_sds_project",
    meaning=(
        "SDS's own project for the client: it holds the secrets SDS makes for itself, and the"
        " instance's access token can read, create, change, and delete secrets there."
    ),
)
CLIENT_PROJECT: Final = BitwardenId(
    name="bitwarden_client_project",
    meaning=(
        "The client's other project: it holds the client's other secrets, such as their working"
        " secrets at their vendors, and the instance's access token only reads it."
    ),
)
API_SERVER: Final = HttpsAddress(
    name="bitwarden_api_server",
    meaning="The address of Bitwarden's API server.",
)
IDENTITY_SERVER: Final = HttpsAddress(
    name="bitwarden_identity_server",
    meaning="The address of Bitwarden's identity server, where the access token logs in.",
)
TIME_LIMIT: Final = WholeNumber(
    name="bitwarden_time_limit",
    meaning=(
        "The seconds one call to Bitwarden may take before it's stopped and couldn't check. The"
        f" default is {DEFAULT_TIME_LIMIT}."
    ),
    lowest=1,
    highest=120,
    zero_allowed=False,
)
BITWARDEN_SETTINGS: Final = (
    ORGANIZATION,
    SDS_PROJECT,
    CLIENT_PROJECT,
    API_SERVER,
    IDENTITY_SERVER,
    TIME_LIMIT,
)


def check_the_projects_differ(settings: Settings) -> None:
    """Refuse when the client's other project is SDS's own project for the client, naming both
    settings. The comparison is exact. Raise `LookupError` when `settings` lacks either one."""
    if settings.value_of(CLIENT_PROJECT) == settings.value_of(SDS_PROJECT):
        raise SettingsRefusedError((f"{CLIENT_PROJECT.name}: it's the same as {SDS_PROJECT.name}",))
