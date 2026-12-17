"""The two login token checkers the instance's paths take, built from the instance's settings (HQ
decision D-128): the client's, for the client's three paths, and the Warden's, for the Warden's read
and act.

`login_checkers` gives them by the names `sds.instance.web.application.web_application` takes them
under, so the wiring hands both to the application in one call and can't swap them:
`web_application(..., **login_checkers(settings, outbound), ...)`. Each is built by its own builder
in `sds.identity_and_secrets.login_settings`, which refuses a bad setting by its name. The start's
settings read has already refused a Warden's view or login that's the client's.
"""

from typing import TypedDict

from sds.identity_and_secrets.login_settings import (
    login_token_checker,
    wardens_login_token_checker,
)
from sds.identity_and_secrets.login_tokens import LoginTokenChecker
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.settings import Settings


class LoginCheckers(TypedDict):
    """The client's checker, and the Warden's, by the application's names for them."""

    checker: LoginTokenChecker
    wardens_checker: LoginTokenChecker


def login_checkers(settings: Settings, outbound: Outbound) -> LoginCheckers:
    """Both checkers, from the login settings in `settings`, each fetching the login service's
    published keys through `outbound`."""
    return LoginCheckers(
        checker=login_token_checker(settings, outbound),
        wardens_checker=wardens_login_token_checker(settings, outbound),
    )
