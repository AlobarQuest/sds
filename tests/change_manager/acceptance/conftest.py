"""Change Manager's acceptance under test: a place as the read gives it for work waiting at
Verify for the client's acceptance, for a test to change; a page's forms; and Change Manager with a
person signed in at the made-up login service, as the answer route's "done when" signs one in."""

from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.sign_in_parts import SIGN_IN_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, STATE_COOKIE
from sds.instance.web import wire
from tests.change_manager.conftest import BUILD, CALLBACK_PATH, client_of

AT_THE_GATE = {
    wire.STAGE: "Verify",
    wire.ROUND: 1,
    wire.FINISHED: False,
    wire.STOPPED: False,
    wire.CANCELLED: False,
    wire.CLOSED: False,
    wire.MERGED_BUT_NOT_DEPLOYED: False,
    wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: False,
    wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP: None,
    wire.MAY_ACCEPT: True,
    wire.REFUSAL: None,
    wire.MAY_DO: [],
}


class Forms(HTMLParser):
    """A page's forms, each its action and its inputs and text boxes, and the page's text."""

    def __init__(self, text):
        super().__init__()
        self.forms = []
        self.texts = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "form":
            self.forms.append({"action": attributes["action"], "inputs": []})
        elif tag in {"input", "textarea"}:
            self.forms[-1]["inputs"].append(attributes)

    def handle_data(self, data):
        self.texts.append(data)

    @property
    def text(self):
        return " ".join(" ".join(self.texts).split())

    def acceptance_forms(self):
        return [form for form in self.forms if form["action"].endswith(ACCEPTANCE_END)]


ACCEPTANCE_END = "/acceptance"


@pytest.fixture
def signed_in(parts, pending, sessions, wardens, made_up_login_service, login_service):
    """Change Manager calling through `caller`, and the session cookie's header of a person signed
    in at the made-up login service as `LOGIN`."""

    def sign_in(caller):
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
        start = client.get(SIGN_IN_PATH)
        query = parse_qs(urlsplit(start.headers["location"]).query)
        state, nonce = query["state"][0], query["nonce"][0]
        made_up_login_service.gives_token(login_service.token(login_service.claims(nonce=nonce)))
        callback = client.get(
            CALLBACK_PATH,
            params={"state": state, "code": "made-up-code-1"},
            headers={"Cookie": f"{STATE_COOKIE}={start.cookies[STATE_COOKIE]}"},
        )
        assert callback.status_code == 303
        cookie = {"Cookie": f"{SESSION_COOKIE}={callback.cookies[SESSION_COOKIE]}"}
        client.cookies.clear()
        return client, cookie

    return sign_in
