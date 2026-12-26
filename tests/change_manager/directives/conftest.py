"""The directives and version limits in Change Manager under test: the client's page and the
Warden's, each signed in, through the caller to the real instance's web application, on a member's
record that holds its onboarding. The record is in memory unless a test takes another. A made-up
instance stands in where a test sets what it replies."""

import secrets
import time
from urllib.parse import urlencode

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.directive_pages import CHANGE_PATH
from sds.change_manager.house_rule_pages import IS_OFF, SWITCH_PATH, WARDENS_DIRECTIVES_PATH
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, WARDENS_SESSION_COOKIE
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web import wire
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.record.onboardings import Onboardings
from sds.record.samples import NOON
from tests.change_manager.conftest import (
    BUILD,
    CHANGE_MANAGER_BASE,
    calls_the_real_instance,
    client_of,
)
from tests.change_manager.test_pages import Page
from tests.instance.web.parts.conftest import THE_CLIENT, THE_WARDEN, Record
from tests.instance.web.wardens_read.conftest import Counts
from tests.members_and_directives.changes_in_force.conftest import THE_NAME, onboard

KIND = WITHIN_ITS_MAJOR_VERSION.name
FORM = "application/x-www-form-urlencoded"
A_CHANGE = {wire.MEMBER: THE_NAME.name, wire.DIRECTIVE: KIND, wire.ANSWER: "set", wire.CHANGES: "0"}
A_SWITCH = {
    wire.MEMBER: THE_NAME.name,
    wire.HOUSE_RULE: "4",
    wire.ON: IS_OFF,
    wire.REASON: "the app is down by design",
    wire.CHANGES: "0",
}


@pytest.fixture
def member_record():
    record = Record()
    onboard(record, THE_NAME)
    return record


@pytest.fixture
def onboardings(member_record):
    return Onboardings(THE_NAME.client, member_record, member_record)


@pytest.fixture
def wardens_token():
    return SecretValue(f"made-up-wardens-token-{secrets.token_hex(16)}")


@pytest.fixture
def real_caller(record, onboardings, token, wardens_token, credential_text, placed):
    return calls_the_real_instance(
        record,
        onboardings,
        credential_text,
        placed,
        checker=Counts(token, THE_CLIENT),
        wardens_checker=Counts(wardens_token, THE_WARDEN),
        clock=lambda: NOON,
    )


class Browser:
    """A browser signed in by one session's cookie, at Change Manager built on one caller."""

    def __init__(self, client, cookie, home, change):
        self.client, self.cookie, self.home, self.change = client, cookie, home, change

    def get(self, path=None):
        self.client.cookies.clear()
        return self.client.get(path or self.home, headers={"Cookie": self.cookie})

    def page(self):
        response = self.get()
        assert response.status_code == 200, response.text
        return Page(response.text)

    def post(self, fields, to=None, **headers):
        """Send `fields` to the path of the browser's own change, or to `to`, as a form on
        Change Manager's own pages does."""
        body = fields if type(fields) is bytes else urlencode(fields).encode()
        sent = {"Cookie": self.cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM}
        self.client.cookies.clear()
        return self.client.post(to or self.change, content=body, headers=sent | headers)

    def fields(self, **typed):
        """What the page's one form sends that has every one of `typed`'s boxes or values: each
        hidden value as the page holds it, and what's typed."""
        found = [
            {each["name"]: each.get("value") for each in form["inputs"]}
            for form in self.page().answer_forms()
        ]
        [fields] = [
            each
            for each in found
            if typed.keys() <= each.keys()
            and all(each[name] in (None, value) for name, value in typed.items())
            and {name for name, value in each.items() if value is None} <= typed.keys()
        ]
        return fields | typed


@pytest.fixture
def browser_of(parts, pending, sessions, wardens, token, wardens_token, wardens_sessions):
    """The client's browser, or the Warden's, at Change Manager calling through `caller`."""

    def of(caller, *, warden=False):
        application = change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=caller,
            wardens=wardens,
        )
        ends = int(time.time()) + 600
        if warden:
            session = wardens_sessions.begin(wardens_token, ends)
            cookie, home = f"{WARDENS_SESSION_COOKIE}={session}", WARDENS_DIRECTIVES_PATH
            change = SWITCH_PATH
        else:
            cookie, home = f"{SESSION_COOKIE}={sessions.begin(token, ends)}", DIRECTIVES_PATH
            change = CHANGE_PATH
        return Browser(client_of(application), cookie, home, change)

    return of


@pytest.fixture
def browser(browser_of, real_caller):
    return browser_of(real_caller)


@pytest.fixture
def wardens_browser(browser_of, real_caller):
    return browser_of(real_caller, warden=True)


def recorded(response, home=DIRECTIVES_PATH):
    """The change was stored, so the browser goes back to the page."""
    return (response.status_code, response.headers.get("location")) == (303, home)
