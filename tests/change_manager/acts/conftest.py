"""The acts on a work, from Change Manager's page to the instance's record: the client's cancel, and
the Warden's close, retry, and lift. Change Manager calls the real instance's web application, on
the in-memory record of one flow, by the flow's time, and each person has a session of their own.
"""

import time
from urllib.parse import urlencode

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.sign_in_parts import SIGN_OUT_PATH, WARDENS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, WARDENS_SESSION_COOKIE
from tests.change_manager.conftest import (
    BUILD,
    CHANGE_MANAGER_BASE,
    calls_the_real_instance,
    client_of,
)
from tests.change_manager.test_pages import Page, work_path
from tests.change_manager.wardens_view.conftest import wardens_token
from tests.decide.conftest import KnowsOneToken
from tests.orchestrator.close.conftest import KnowsOneToken as NamesTheWarden

__all__ = ["wardens_token"]

LIFETIME = 600
CONFIRMED = {"confirm": "yes"}
FORM = {"Origin": CHANGE_MANAGER_BASE, "Content-Type": "application/x-www-form-urlencoded"}


class Person:
    """One person at Change Manager's pages, signed in with `cookie`."""

    def __init__(self, client, cookie, path):
        self.client = client
        self.headers = {"Cookie": cookie}
        self.path = path

    def page(self):
        response = self.client.get(self.path, headers=self.headers)
        assert response.status_code == 200, response.text
        return Page(response.text)

    def forms(self):
        """Each act's form on the work's page, by the act's name."""
        forms = [form for form in self.page().forms if form["action"] != SIGN_OUT_PATH]
        return {form["action"].rsplit("/", 1)[1]: form for form in forms}

    def acts(self):
        """The acts the work's page has a form for, in name order; a form of another kind too."""
        return sorted(self.forms())

    def post(self, action, fields=None, **headers):
        fields = CONFIRMED if fields is None else fields
        sent = FORM | self.headers | headers
        return self.client.post(action, content=urlencode(fields), headers=sent)

    def does(self, act):
        """Send the page's own form of `act`, its box ticked."""
        form = self.forms()[act]
        [box] = form["inputs"]
        assert (box["type"], "required" in box) == ("checkbox", True)
        return self.post(form["action"], {box["name"]: box["value"]})


@pytest.fixture
def people(
    parts,
    pending,
    sessions,
    wardens,
    wardens_sessions,
    token,
    wardens_token,
    onboardings,
    credential_text,
    placed,
):
    """The client and the Warden at the pages of a flow's work, whose record the instance reads. The
    tokens each session holds can be changed, so a test can give a person another's login."""

    def at(flow, clients_token=token, the_wardens_token=wardens_token):
        caller = calls_the_real_instance(
            flow.record,
            onboardings,
            credential_text,
            placed,
            checker=KnowsOneToken(token),
            wardens_checker=NamesTheWarden(wardens_token),
            clock=lambda: flow.now,
        )
        client = client_of(
            change_manager_application(
                BUILD,
                sign_in_parts=parts,
                pending=pending,
                sessions=sessions,
                caller=caller,
                wardens=wardens,
            )
        )
        ends = int(time.time()) + LIFETIME
        path = work_path(flow.work)
        return (
            Person(client, f"{SESSION_COOKIE}={sessions.begin(clients_token, ends)}", path),
            Person(
                client,
                f"{WARDENS_SESSION_COOKIE}={wardens_sessions.begin(the_wardens_token, ends)}",
                f"{WARDENS_PATH}{path}",
            ),
        )

    return at
