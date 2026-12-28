"""The parts a sign-in needs, built from Change Manager's settings when it starts (rule 20).

The sign-in token check (`SignInTokenChecker`) is built from the login service, its published keys,
and the client's Change Manager, as the login service names it: the audience its tokens are made
for, and the client ID a sign-in names. The login service's two sign-in addresses, and the one that
ends its session when the setting names it, are each judged here, after the check is built, so a bad
host they share with the login service is refused by the login service's name: each must be on the
login service's host, and have a path of a URL path's characters, with no dot segment, escaped or
not. The outbound guard would refuse such a path on every sign-in; it's refused once, here, at
start.

Change Manager's own address's path is where the login service sends the person back, and where the
callback's route is mounted (`callback_path`). It's judged here too: a URL path's characters, with
no dot segment. It also can't be one of Change Manager's own paths (`is_its_own`): `/`, another of
`FIXED_PATHS`, `WORKS_PATH`, `ONBOARDING_PATH`, `DIRECTIVES_PATH`, `EXPOSURES_PATH`, or
`WARDENS_PATH`, or a path under one. It can't hold a `%` escape, since a route is matched on the
path with its escapes undone, so one mounted at an escape never answers.

Change Manager's own origin (`SignInParts.origin`) is `https://` and the address's host, as
`host_and_path` gives it, in lowercase. A form's POST is answered only when its one `Origin` header
is that origin, in any case (`from_its_own_origin`), the one home of that check.

The Warden's sign-in (`wardens_sign_in_parts`) is the same sign-in at the same login service, with
the Warden's view as its audience and client ID (D-128): its check is built for that audience, and
the login service sends the Warden back to `WARDENS_CALLBACK_PATH` on Change Manager's own origin,
an address the login service registers for the Warden's view. A Warden's view that's the client's
Change Manager is refused, as the instance refuses it: each check compares a token's audience
exactly, so a token for one would sign in as the other.

A refusal names its setting and never its value. A check's refusal about one of its parts is turned
into one that names that part's setting, as the instance's login settings do; a refusal about no
part is raised as it is.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final
from urllib.parse import unquote

from starlette.datastructures import Headers

from sds.change_manager.settings import (
    CHANGE_MANAGER_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_END_SESSION,
    LOGIN_SERVICE_TOKEN,
)
from sds.identity_and_secrets.address_characters import HTTPS_SCHEME
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN_SERVICE,
    SETTING_OF,
    WARDENS_SETTING_OF,
    WARDENS_VIEW,
)
from sds.identity_and_secrets.login_tokens import CheckerRefusedError, Part, SignInTokenChecker
from sds.identity_and_secrets.outbound import DOT_SEGMENTS, PATH, Outbound
from sds.instance.kinds import HttpsAddress, Setting, host_and_path
from sds.instance.settings import Settings, SettingsRefusedError

NOT_A_PLAIN_PATH: Final = (
    "it has no path, or one with a dot segment or a character a path can't hold"
)
A_FIXED_PATH: Final = "its path is / or another of Change Manager's own paths"
AN_ESCAPE: Final = "its path holds a % escape, which no route answers"
# Change Manager's own paths: the live route's (`sds.instance.web.every_application`), its version,
# the check of its credential (`sds.change_manager.credential_check`), the sign-in's start and
# sign-out, and its home page. Its works' pages are `WORKS_PATH` and every path under it, its
# onboardings' pages `ONBOARDING_PATH` and every path under it, its page of directives and version
# limits `DIRECTIVES_PATH` and every path under it, its marks of an exposed credential
# `EXPOSURES_PATH` and every path under it; the Warden's page, sign-in, and callback are
# `WARDENS_PATH` and paths under it.
LIVE_PATH: Final = "/health/live"
VERSION_PATH: Final = "/version"
CREDENTIAL_CHECK_PATH: Final = "/health/credential"
SIGN_IN_PATH: Final = "/sign-in"
SIGN_OUT_PATH: Final = "/sign-out"
HOME_PATH: Final = "/"
FIXED_PATHS: Final = frozenset(
    {LIVE_PATH, VERSION_PATH, CREDENTIAL_CHECK_PATH, SIGN_IN_PATH, SIGN_OUT_PATH, HOME_PATH}
)
WORKS_PATH: Final = "/works"
ONBOARDING_PATH: Final = "/onboarding"
DIRECTIVES_PATH: Final = "/directives"
EXPOSURES_PATH: Final = "/exposures"
WARDENS_PATH: Final = "/warden"
WARDENS_SIGN_IN_PATH: Final = f"{WARDENS_PATH}/sign-in"
WARDENS_CALLBACK_PATH: Final = f"{WARDENS_PATH}/signed-in"
WARDENS_WORKS_PATH: Final = f"{WARDENS_PATH}{WORKS_PATH}"
WARDENS_ONBOARDING_PATH: Final = f"{WARDENS_PATH}{ONBOARDING_PATH}"
WARDENS_DIRECTIVES_PATH: Final = f"{WARDENS_PATH}{DIRECTIVES_PATH}"
THE_CLIENTS_VIEW: Final = f"it's the same as {CHANGE_MANAGER.name}"


def is_its_own(path: str) -> bool:
    """Whether `path` is one of Change Manager's own paths, which no callback can be mounted at."""
    return path in FIXED_PATHS or any(
        path == own or path.startswith(f"{own}/")
        for own in (WORKS_PATH, ONBOARDING_PATH, DIRECTIVES_PATH, EXPOSURES_PATH, WARDENS_PATH)
    )


def from_its_own_origin(headers: Headers, origin: str) -> bool:
    """Whether the request's headers hold one `Origin`, and it's `origin`, in any case. An absent
    one, or `null`, isn't."""
    given = headers.getlist("origin")
    return len(given) == 1 and given[0].lower() == origin


@dataclass(frozen=True)
class SignInParts:
    """What a sign-in's start and finish are built from: the check, the outbound guard the check
    and the exchange send through, and the settings they use. `change_manager` is the client ID
    the sign-in names, and the audience its check accepts; `change_manager_address` is where the
    login service sends the person back; and `end_session_address` is where signing out sends the
    browser, or None when no setting names it. None of it is a secret."""

    checker: SignInTokenChecker
    outbound: Outbound
    authorization_address: str
    token_host: str
    token_path: str
    change_manager: str
    change_manager_address: str
    callback_path: str
    origin: str
    end_session_address: str | None


def sign_in_parts(settings: Settings, outbound: Outbound) -> SignInParts:
    """The sign-in's parts from `settings`, or a `SettingsRefusedError` naming the setting it
    refuses. A refusal that isn't about a setting is raised as it is."""
    return _parts(settings, outbound, SETTING_OF)


def wardens_sign_in_parts(settings: Settings, outbound: Outbound) -> SignInParts:
    """The Warden's sign-in's parts from `settings`: the client's, with the Warden's view as the
    audience and client ID, and the Warden's callback on Change Manager's own origin. A refusal
    names the setting it refuses."""
    if settings.value_of(WARDENS_VIEW) == settings.value_of(CHANGE_MANAGER):
        raise SettingsRefusedError((f"{WARDENS_VIEW.name}: {THE_CLIENTS_VIEW}",))
    parts = _parts(settings, outbound, WARDENS_SETTING_OF)
    return replace(
        parts,
        change_manager_address=f"{parts.origin}{WARDENS_CALLBACK_PATH}",
        callback_path=WARDENS_CALLBACK_PATH,
    )


def _parts(
    settings: Settings, outbound: Outbound, setting_of: Mapping[Part, Setting[str]]
) -> SignInParts:
    """The parts of a sign-in for the audience `setting_of` names, coming back at Change Manager's
    own address."""
    checker = _checker(settings, outbound, setting_of)
    login_host, _path = host_and_path(settings.value_of(LOGIN_SERVICE))
    authorization = settings.value_of(LOGIN_SERVICE_AUTHORIZATION)
    _judged(LOGIN_SERVICE_AUTHORIZATION, authorization, login_host)
    token_host, token_path = _judged(
        LOGIN_SERVICE_TOKEN, settings.value_of(LOGIN_SERVICE_TOKEN), login_host
    )
    end_session = settings.value_of(LOGIN_SERVICE_END_SESSION) or None
    if end_session is not None:
        _judged(LOGIN_SERVICE_END_SESSION, end_session, login_host)
    change_manager_address = settings.value_of(CHANGE_MANAGER_ADDRESS)
    return SignInParts(
        checker=checker,
        outbound=outbound,
        authorization_address=authorization,
        token_host=token_host,
        token_path=token_path,
        change_manager=settings.value_of(setting_of[Part.AUDIENCE]),
        change_manager_address=change_manager_address,
        callback_path=_callback_path(change_manager_address),
        origin=_origin(change_manager_address),
        end_session_address=end_session,
    )


def _checker(
    settings: Settings, outbound: Outbound, setting_of: Mapping[Part, Setting[str]]
) -> SignInTokenChecker:
    """The sign-in token check for the audience `setting_of` names, or a refusal naming the
    setting of the part it refuses. A refusal about no part is raised as it is."""
    try:
        return SignInTokenChecker(
            issuer=settings.value_of(setting_of[Part.ISSUER]),
            keys_address=settings.value_of(setting_of[Part.KEYS_ADDRESS]),
            audience=settings.value_of(setting_of[Part.AUDIENCE]),
            outbound=outbound,
        )
    except CheckerRefusedError as error:
        if error.part is None:
            raise
        raise SettingsRefusedError((f"{setting_of[error.part].name}: {error}",)) from error


def _judged(setting: HttpsAddress, address: str, login_host: str) -> tuple[str, str]:
    """The address's host and path, once both are judged; otherwise a refusal naming `setting`."""
    host, path = host_and_path(address)
    if host != login_host:
        raise SettingsRefusedError((f"{setting.name}: it isn't on the login service's host",))
    _judge_path(setting, path)
    return host, path


def _callback_path(address: str) -> str:
    """The path of Change Manager's own `address`, where the callback's route is mounted, once it's
    judged; otherwise a refusal naming its setting."""
    _host, path = host_and_path(address)
    _judge_path(CHANGE_MANAGER_ADDRESS, path)
    if is_its_own(path):
        raise SettingsRefusedError((f"{CHANGE_MANAGER_ADDRESS.name}: {A_FIXED_PATH}",))
    if "%" in path:
        raise SettingsRefusedError((f"{CHANGE_MANAGER_ADDRESS.name}: {AN_ESCAPE}",))
    return path


def _origin(address: str) -> str:
    host, _path = host_and_path(address)
    return f"{HTTPS_SCHEME}{host}".lower()


def _judge_path(setting: HttpsAddress, path: str) -> None:
    if PATH.fullmatch(path) is None or DOT_SEGMENTS & set(unquote(path).split("/")):
        raise SettingsRefusedError((f"{setting.name}: {NOT_A_PLAIN_PATH}",))
