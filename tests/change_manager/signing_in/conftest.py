"""A person's browser at Change Manager, signed in and out as the client or the Warden through the
real sign-in routes and the made-up login service, and the made-up instance behind its pages."""

import copy
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from sds.change_manager.sign_in_routes import (
    SESSION_COOKIE,
    STATE_COOKIE,
    WARDENS_SESSION_COOKIE,
    WARDENS_STATE_COOKIE,
)
from sds.instance.web import wire
from sds.instance.web.record_reply import onboarding_reply
from sds.instance.web.request_ids import HEADER
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.record.member_entries import MemberName
from sds.record.onboardings import ShownOnboarding
from sds.record.samples import onboarding_proposed
from tests.change_manager.acceptance.conftest import AT_THE_GATE
from tests.change_manager.conftest import (
    CALLBACK_PATH,
    CHANGE_MANAGER_BASE,
    WORK,
    AnswersAfterReading,
)
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE

FORM = "application/x-www-form-urlencoded"


@dataclass(frozen=True)
class Door:
    """One way in, by the addresses a person's browser meets."""

    start: str
    home: str
    callback: str
    state: str
    session: str
    claims: dict


CLIENTS = Door("/sign-in", "/", CALLBACK_PATH, STATE_COOKIE, SESSION_COOKIE, {})
WARDENS = Door(
    "/warden/sign-in",
    "/warden",
    "/warden/signed-in",
    WARDENS_STATE_COOKIE,
    WARDENS_SESSION_COOKIE,
    {"aud": WARDENS_AUDIENCE, "sub": THE_WARDENS_LOGIN},
)
DOORS = pytest.mark.parametrize("door", [CLIENTS, WARDENS], ids=["client", "warden"])


class Seen(HTMLParser):
    """A page as a person meets it: its links, its forms with what each would send, and its text in
    plain view and behind a closed control."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.links, self.forms, self.boxes = {}, [], {}
        self.plain, self.detail = [], []
        self._depth, self._in_form, self._box = 0, False, None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        given = dict(attrs)
        if tag == "details":
            assert "open" not in given
            self._depth += 1
        elif tag == "a":
            self.links[given["href"]] = given
        elif tag == "form":
            self._in_form = True
            self.forms.append({"action": given["action"], "fields": {}})
        elif tag == "input":
            self._holds(given, given.get("value", ""))
        elif tag == "textarea":
            self._box, self._text = given, []

    def _holds(self, given, value):
        self.boxes[given.get("id")] = value
        if self._in_form and "name" in given and given.get("type") not in {"radio", "checkbox"}:
            self.forms[-1]["fields"][given["name"]] = value

    def handle_endtag(self, tag):
        if tag == "details":
            self._depth -= 1
        elif tag == "form":
            self._in_form = False
        elif tag == "textarea":
            # A browser drops one newline right after the tag.
            self._holds(self._box, "".join(self._text).removeprefix("\n"))
            self._box = None

    def handle_data(self, data):
        if self._box is not None:
            self._text.append(data)
        else:
            (self.detail if self._depth else self.plain).append(data)

    @property
    def text(self):
        return " ".join(" ".join(self.plain).split())

    def form_to(self, ending):
        [form] = [form for form in self.forms if form["action"].endswith(ending)]
        return form


def is_a_page(response, status):
    """The response as a page with `status`, never JSON, with no script, and nothing kept."""
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert "<script" not in response.text and "javascript:" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-security-policy"].startswith("default-src 'none'")
    return Seen(response.text)


def is_an_error_page(response, status):
    """The page, with the request's id behind its closed control and nowhere in plain view."""
    page = is_a_page(response, status)
    assert response.headers[HEADER] in " ".join(page.detail)
    assert response.headers[HEADER] not in page.text
    return page


class Person:
    """A browser: it keeps the cookies Change Manager sets, and posts from its own origin."""

    def __init__(self, client, login_service, made_up_login_service):
        self.client = client
        self.login_service, self.made_up = login_service, made_up_login_service
        self.cookies = {}

    def _sent(self, method, path, **options):
        self.client.cookies.clear()
        headers = dict(options.pop("headers", {}))
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{name}={each}" for name, each in self.cookies.items())
        response = self.client.request(method, path, headers=headers, **options)
        for name, value in response.cookies.items():
            self.cookies[name] = value
        for each in response.headers.get_list("set-cookie"):
            if "Max-Age=0" in each:
                self.cookies.pop(each.split("=", 1)[0], None)
        return response

    def get(self, path, **options):
        return self._sent("GET", path, **options)

    def post(self, path, fields=None, **headers):
        body = fields if type(fields) is bytes else urlencode(fields or {}).encode()
        sent = {"Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM} | headers
        return self._sent("POST", path, content=body, headers=sent)

    def comes_back(self, door, link=None, reply=None, **params):
        """Starts a sign-in at `link`, or the door's own start, and gives the callback's answer:
        signed in, unless `reply` is what the login service gives, or `params` change the query."""
        started = self.get(link or door.start)
        assert started.status_code == 303
        query = parse_qs(urlsplit(started.headers["location"]).query)
        claims = {"nonce": query["nonce"][0], "exp": int(time.time()) + 600} | door.claims
        if reply is None:
            token = self.login_service.token(self.login_service.claims(**claims))
            self.made_up.gives_token(token)
        else:
            self.made_up.gives(*reply)
        asked = {"state": query["state"][0], "code": "made-up-code-1"} | params
        return self.get(door.callback, params=asked)

    def signs_in(self, door, link=None):
        response = self.comes_back(door, link)
        assert response.status_code == 303, response.text
        return response.headers["location"]

    def session_ends(self, door):
        """The session is gone from Change Manager, as at its end. The browser's cookie stays."""
        self.cookies[door.session] = "made-up-ended-session"


@pytest.fixture
def instance(read_body):
    """The made-up instance with one work that waits for the client's answer."""
    made_up = AnswersAfterReading()
    made_up.replies(200, read_body)
    return made_up


@pytest.fixture
def person(change_manager, login_service, made_up_login_service):
    return Person(change_manager, login_service, made_up_login_service)


# The forms with typed text.

TYPED = '\n<b>zz-typed</b> "quoted" & </textarea><script>1</script>\r\nsecond line'
ONE_LINE = 'zz-typed <b>"quoted"</b> & more'
WORKS_PAGE = f"/works/{WORK}"
DEPENDENCY = "left-pad"


@dataclass(frozen=True)
class Form:
    """A form with typed text: where it's posted from and to, what it sends, and the boxes that
    hold the text once the page is open again."""

    door: Door
    page: str
    action: str
    fields: Callable[[dict], dict]
    boxes: dict
    body: Callable[[dict], dict]


def a_record(read_body, place=None):
    body = copy.deepcopy(read_body)
    body[wire.WORKS][0][wire.PLACE] = place
    onboarding = ShownOnboarding(
        proposed=onboarding_proposed(MemberName("client-1", "member-1")), answer=None
    )
    body[wire.ONBOARDINGS] = [onboarding_reply(onboarding)[wire.ONBOARDING]]
    return json.loads(json.dumps(body))


def in_force(*limits, warden=False):
    kind = WITHIN_ITS_MAJOR_VERSION.name
    parts = {
        wire.DIRECTIVES: [
            {wire.DIRECTIVE: kind, wire.ON: False, wire.CHANGES: 0, wire.ON_OFFER: True}
        ],
        wire.VERSION_LIMITS: [
            {wire.VERSION_LIMIT: name, wire.BELOW: "5.0.0", wire.CHANGES: 1} for name in limits
        ],
    }
    if warden:
        never = {wire.ON: True, wire.CHANGES: 0, wire.AT: None, wire.REASON: None}
        parts[wire.HOUSE_RULES] = [{wire.HOUSE_RULE: rule} | never for rule in (4, 5)]
    else:
        parts[wire.HOUSE_RULES_OFF] = []
    return {wire.MEMBERS: [{wire.MEMBER: "member-1", wire.PARTS: parts}]}


def version_answer(body):
    [version] = body[wire.WORKS][0][wire.VERSIONS]
    return {"fingerprint": version[wire.FINGERPRINT], "choice": "refuse", "reason": TYPED}


def onboardings_answer(body):
    [onboarding] = body[wire.ONBOARDINGS]
    return {"fingerprint": onboarding[wire.FINGERPRINT], "choice": "refuse", "reason": TYPED}


LIMIT = {"member": "member-1", "version_limit": DEPENDENCY, "answer": "set", "below": ONE_LINE}
SWITCH = {"member": "member-1", "house_rule": "5", "on": "off", "reason": ONE_LINE, "changes": "0"}
FORMS = {
    "an answer": Form(
        CLIENTS,
        WORKS_PAGE,
        f"{WORKS_PAGE}/versions/1/answer",
        version_answer,
        {"reason-1": TYPED},
        a_record,
    ),
    "not accepting a result": Form(
        CLIENTS,
        WORKS_PAGE,
        f"{WORKS_PAGE}/rounds/1/acceptance",
        lambda _body: {"acceptance": wire.NOT_ACCEPT, "reason": TYPED},
        {"acceptance-reason-1": TYPED},
        lambda body: a_record(body, AT_THE_GATE),
    ),
    "an onboarding's answer": Form(
        CLIENTS,
        "/onboarding/member-1",
        "/onboarding/member-1/answer",
        onboardings_answer,
        {"reason": TYPED},
        a_record,
    ),
    "a new version limit": Form(
        CLIENTS,
        "/directives",
        "/directives/change",
        lambda _body: LIMIT | {"changes": "0"},
        {"version_limit-0": DEPENDENCY, "below-0": ONE_LINE},
        lambda _body: in_force(),
    ),
    "a version limit that's set": Form(
        CLIENTS,
        "/directives",
        "/directives/change",
        lambda _body: LIMIT | {"changes": "1"},
        {"below-0-1": ONE_LINE},
        lambda _body: in_force("another", DEPENDENCY),
    ),
    "the Warden's switch": Form(
        WARDENS,
        "/warden/directives",
        "/warden/directives/switch",
        lambda _body: SWITCH,
        {"reason-0-5": ONE_LINE},
        lambda _body: in_force(warden=True),
    ),
}


def without_the_form(body):
    """The body `a_record` gave, once its version and its onboarding are answered and its work
    waits at no round, so none of their forms is on a page."""
    for work in body[wire.WORKS]:
        work[wire.PLACE] = None
        work[wire.VERSIONS][0] |= {wire.MAY_ANSWER: False, wire.REFUSAL: "ANSWERED"}
    for onboarding in body[wire.ONBOARDINGS]:
        answer = {wire.ANSWER: "approve", wire.REASON: None, wire.BY: "someone"}
        onboarding |= {wire.MAY_ANSWER: False, wire.ANSWER: answer}
    return body
