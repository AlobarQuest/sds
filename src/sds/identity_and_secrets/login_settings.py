"""The login token check's settings, and the checker built from them (HQ decision D-106; rule 20).

An instance checks a client's login token against the login service and the login its settings
name. Four settings say them: the login service (its issuer), its published keys (the address of
the keys it publishes), the client's Change Manager (the audience its tokens are made for), and the
login (the one subject the instance accepts).

The kinds refuse a value of the wrong form when the settings are read. Whether the published keys
are on the login service's host, with a path, is the checker's to say: the builder gives the read
values to the checker, and turns each of its refusals into one that names the setting. A refusal
never repeats a value: the checker's own refusals don't, and the builder adds only a setting's name.
"""

from typing import Final

from sds.identity_and_secrets.login_tokens import LoginTokenChecker
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.kinds import LONGEST_NAME, BoundedName, HttpsAddress
from sds.instance.settings import Settings, SettingsRefusedError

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

# How the checker names the part it refuses, at the start of its refusal, with the setting that
# gives that part. "the keys address " ends in a space, so it isn't read as "the keys are ...".
_PARTS: Final = (
    ("the issuer ", LOGIN_SERVICE),
    ("the keys address ", PUBLISHED_KEYS),
    ("the audience ", CHANGE_MANAGER),
    ("the login ", LOGIN),
)


def login_token_checker(settings: Settings, outbound: Outbound) -> LoginTokenChecker:
    """The checker for the login settings in `settings`, or a refusal naming the setting it
    refuses. A refusal that isn't about a setting is raised as it is."""
    try:
        return LoginTokenChecker(
            issuer=settings.value_of(LOGIN_SERVICE),
            keys_address=settings.value_of(PUBLISHED_KEYS),
            audience=settings.value_of(CHANGE_MANAGER),
            login=settings.value_of(LOGIN),
            outbound=outbound,
        )
    except ValueError as error:
        said = str(error)
        named = [setting for part, setting in _PARTS if said.startswith(part)]
        if not named:
            raise
        raise SettingsRefusedError((f"{named[0].name}: {said}",)) from error
