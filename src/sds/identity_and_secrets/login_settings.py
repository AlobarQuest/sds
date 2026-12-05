"""The login token checks' settings, and the checkers built from them (HQ decisions D-106 and
D-128; rule 20).

An instance checks a client's login token against the login service and the login its settings
name. Four settings say them: the login service (its issuer), its published keys (the address of
the keys it publishes), the client's Change Manager (the audience its tokens are made for), and the
login (the one subject the instance accepts).

The Warden's login token is checked by a second checker, which names the Warden. There's one
login service: in Phase 2 it's Alobar ID, and the Warden signs in to the system-wide view through
it too, so the Warden's checker shares the login service and its published keys. Two more settings
say the rest: the Warden's system-wide view (the audience of the Warden's tokens) and the Warden's
one login.

The kinds refuse a value of the wrong form when the settings are read. Whether the issuer's path is
plain, and whether the published keys are on the login service's host, with a path, is the checker's
to say: each builder gives the read values to the checker, and turns each refusal that names a part
into one that names that part's setting. A refusal with no part is raised as it is. A refusal never
repeats a value: the checker's own refusals don't, and the builder adds only a setting's name.
"""

from collections.abc import Mapping
from typing import Final

from sds.identity_and_secrets.login_tokens import CheckerRefusedError, LoginTokenChecker, Part
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.kinds import LONGEST_NAME, BoundedName, HttpsAddress, Setting
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.actors import ActorKind

LOGIN_SERVICE: Final = HttpsAddress(
    name="login_service",
    meaning="The login service, by the issuer address its tokens name.",
)
PUBLISHED_KEYS: Final = HttpsAddress(
    name="login_service_published_keys",
    meaning="The address of the keys the login service publishes, on its host.",
)
CHANGE_MANAGER: Final = BoundedName(
    name="change_manager",
    meaning="The client's Change Manager, as the login service names it: its tokens' audience.",
    longest=LONGEST_NAME,
)
LOGIN: Final = BoundedName(
    name="login",
    meaning="The one login this instance accepts: the subject of a client's login token.",
    longest=LONGEST_NAME,
)
LOGIN_SETTINGS: Final = (LOGIN_SERVICE, PUBLISHED_KEYS, CHANGE_MANAGER, LOGIN)

# The setting that gives each part the checker is built from.
SETTING_OF: Final = {
    Part.ISSUER: LOGIN_SERVICE,
    Part.KEYS_ADDRESS: PUBLISHED_KEYS,
    Part.AUDIENCE: CHANGE_MANAGER,
    Part.LOGIN: LOGIN,
}

WARDENS_VIEW: Final = BoundedName(
    name="wardens_view",
    meaning=(
        "The Warden's system-wide view, as the login service names it: the audience of the"
        " Warden's tokens."
    ),
    longest=LONGEST_NAME,
)
WARDENS_LOGIN: Final = BoundedName(
    name="wardens_login",
    meaning="The Warden's one login: the subject of the Warden's token.",
    longest=LONGEST_NAME,
)
WARDENS_LOGIN_SETTINGS: Final = (LOGIN_SERVICE, PUBLISHED_KEYS, WARDENS_VIEW, WARDENS_LOGIN)

# The setting that gives each part the Warden's checker is built from.
WARDENS_SETTING_OF: Final = {
    Part.ISSUER: LOGIN_SERVICE,
    Part.KEYS_ADDRESS: PUBLISHED_KEYS,
    Part.AUDIENCE: WARDENS_VIEW,
    Part.LOGIN: WARDENS_LOGIN,
}


def login_token_checker(settings: Settings, outbound: Outbound) -> LoginTokenChecker:
    """The client's checker for the login settings in `settings`, or a refusal naming the setting
    it refuses. A refusal that isn't about a setting is raised as it is."""
    return _checker(settings, outbound, SETTING_OF, ActorKind.PERSON_AT_THE_CLIENT)


def wardens_login_token_checker(settings: Settings, outbound: Outbound) -> LoginTokenChecker:
    """The Warden's checker for the Warden's login settings in `settings`, or a refusal naming the
    setting it refuses. A refusal that isn't about a setting is raised as it is."""
    return _checker(settings, outbound, WARDENS_SETTING_OF, ActorKind.WARDEN)


def _checker(
    settings: Settings,
    outbound: Outbound,
    setting_of: Mapping[Part, Setting[str]],
    person: ActorKind,
) -> LoginTokenChecker:
    try:
        return LoginTokenChecker(
            issuer=settings.value_of(setting_of[Part.ISSUER]),
            keys_address=settings.value_of(setting_of[Part.KEYS_ADDRESS]),
            audience=settings.value_of(setting_of[Part.AUDIENCE]),
            login=settings.value_of(setting_of[Part.LOGIN]),
            person=person,
            outbound=outbound,
        )
    except CheckerRefusedError as error:
        if error.part is None:
            raise
        raise SettingsRefusedError((f"{setting_of[error.part].name}: {error}",)) from error
