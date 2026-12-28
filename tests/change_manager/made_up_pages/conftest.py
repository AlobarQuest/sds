"""Every page a client can see in Change Manager, and each state it can be in, made by the real page
code from made-up data (`docs/operations/client-pages.md`).

The pages read `tests/change_manager/made_up_works/`'s records through the real instance's web
application: a work at each stage, one that waits for the client's answer and one for their
acceptance, and work that's stuck, stopped, held, refused, expired, cancelled, closed, and finished,
through each of the two doors; and the onboardings of the record's samples.

The made-up instance stands in for what a real one gives only when something is wrong, and for one
work that holds every kind of entry in the record's samples.
"""

import copy
import dataclasses
import json
import time
from urllib.parse import quote, urlencode

import pytest

from sds.change_manager.answer_form import CHOICE, FINGERPRINT, MOST_BYTES, REASON
from sds.change_manager.application import change_manager_application
from sds.change_manager.caller import Caller
from sds.change_manager.directive_pages import CHANGE_PATH
from sds.change_manager.exposure_pages import EXPOSURE, MARK_PATH
from sds.change_manager.sign_in_parts import (
    DIRECTIVES_PATH,
    HOME_PATH,
    ONBOARDING_PATH,
    WORKS_PATH,
)
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from sds.instance.web.never_shown import rows_shown
from sds.intake.answers import Refusal
from sds.intake.something_happened import facts_work
from sds.members_and_directives.kinds_of_change import (
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.onboardings import Onboardings
from sds.record.read_the_record import Unreadable
from sds.record.samples import (
    every_kind,
)
from tests.change_manager.conftest import (
    BUILD,
    CHANGE_MANAGER_BASE,
    INSTANCE,
    AnswersAfterReading,
    calls_the_real_instance,
    client_of,
    failing_change_manager,
    page_body,
    to_the_instance,
)
from tests.change_manager.made_up_works.conftest import (
    BAKERY,
    BEGAN,
    PEOPLES,
    SHOP,
    Story,
    exposes,
    not_as_planned,
    on_its_own,
    on_its_way,
    onboards,
)
from tests.change_manager.signing_in.conftest import (
    CLIENTS,
    FORMS,
    ONE_LINE,
    TYPED,
    WARDENS,
    Person,
    Seen,
    without_the_form,
)
from tests.change_manager.test_reading import PLACE
from tests.decide.conftest import KnowsOneToken
from tests.identity_and_secrets.conftest import LOGIN_HOST
from tests.instance.web.parts.conftest import Record
from tests.orchestrator.conftest import InMemoryRecord

FORM = "application/x-www-form-urlencoded"


class Browser:
    """The client's browser, at Change Manager built on one caller."""

    def __init__(self, client, cookie):
        self.client, self.cookie = client, cookie

    def get(self, path, signed_in=True):
        self.client.cookies.clear()
        return self.client.get(path, headers={"Cookie": self.cookie} if signed_in else {})

    def post(self, path, fields, **headers):
        self.client.cookies.clear()
        sent = {"Cookie": self.cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM}
        body = fields if type(fields) is bytes else urlencode(fields).encode()
        return self.client.post(path, content=body, headers=sent | headers)


@pytest.fixture
def browser_on(parts, pending, sessions, wardens, token):
    """A browser signed in as the client, at Change Manager calling through `caller`."""

    def on(caller):
        application = change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=caller,
            wardens=wardens,
        )
        session = sessions.begin(token, int(time.time()) + 600)
        return Browser(client_of(application), f"{SESSION_COOKIE}={session}")

    return on


@pytest.fixture
def real_browser(browser_on, credential_text, placed, token):
    """The client's browser, through the real instance on the two records."""

    def on(record, member_record):
        latest = max((entry.at for entry in record.kept), default=BEGAN)
        caller = calls_the_real_instance(
            record,
            Onboardings(BAKERY.name, member_record, member_record),
            credential_text,
            placed,
            checker=KnowsOneToken(token),
            clock=lambda: latest,
            portfolio=PEOPLES,
        )
        return browser_on(caller)

    return on


def work_path(work):
    return f"{WORKS_PATH}/{quote(work, safe='')}"


def onboarding_path(member):
    return f"{ONBOARDING_PATH}/{member}"


@pytest.fixture
def pages_that_read(real_browser):
    """Each page that reads the record, by its name."""
    record, member_record = InMemoryRecord(), Record()
    works = on_its_way(record) | on_its_own(record) | not_as_planned(record)
    exposes(record)
    members = onboards(member_record)
    # A work whose first entry the record doesn't hold.
    lost = Story(record, SHOP)
    lost.work = facts_work(MemberName(client=BAKERY.name, name=SHOP), "npm chalk 5.0.0 to 5.0.1")
    lost.moves(Stage.INTAKE)
    browser = real_browser(record, member_record)
    paths = {"home": HOME_PATH}
    paths["directives-and-version-limits"] = DIRECTIVES_PATH
    paths |= {f"work-{name}": work_path(story.work) for name, story in works.items()}
    paths |= {f"onboarding-{name}": onboarding_path(who) for name, who in members.items()}
    shown = {name: browser.get(path) for name, path in paths.items()}
    errors = {
        "error-work-couldnt-be-read": browser.get(work_path(lost.work)),
        "error-no-such-work": browser.get(work_path("no-such-work")),
        "error-no-such-onboarding": browser.get(onboarding_path("no-such-member")),
        "error-no-such-page": browser.get(f"{HOME_PATH}?page=99"),
        "error-signed-out-of-a-page": browser.get(work_path("any"), signed_in=False),
        "signed-out-home": browser.get(HOME_PATH, signed_in=False),
    }
    member_record.unread.add(MemberName(client=BAKERY.name, name=SHOP))
    shown["directives-and-version-limits-couldnt-be-read"] = browser.get(DIRECTIVES_PATH)
    empty = real_browser(InMemoryRecord(), Record())
    shown["home-with-nothing"] = empty.get(HOME_PATH)
    shown["directives-with-no-member"] = empty.get(DIRECTIVES_PATH)
    for name, response in shown.items():
        assert response.status_code == 200 or "couldnt" in name, (name, response.text)
    assert [each.status_code for each in errors.values()] == [503, 404, 404, 404, 401, 200]
    return {name: response.text for name, response in (shown | errors).items()}


@pytest.fixture
def made_up(browser_on, placed, work_body, read_body):
    """The client's browser on a made-up instance, which gives a read `read_body`'s one work."""
    instance = AnswersAfterReading()
    instance.replies(200, read_body)
    return instance, browser_on(Caller(INSTANCE, to_the_instance(instance), placed))


@pytest.fixture
def pages_of_a_made_up_instance(made_up, read_body):
    """The pages of a work with every kind of entry the record's samples hold, of work a close left
    behind, and of what couldn't be checked, by name."""
    instance, browser = made_up
    [work] = read_body[wire.WORKS]
    path = work_path(work[wire.WORK])
    places = {
        "work-with-every-kind-of-entry": {},
        "work-closed-after-its-merge": {
            wire.CLOSED: True,
            wire.MERGED_BUT_NOT_DEPLOYED: True,
            wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: ["PAGE_SIZE"],
        },
        "work-closed-and-couldnt-check-what-it-left": {
            wire.CLOSED: True,
            wire.MERGED_BUT_NOT_DEPLOYED: None,
            wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: None,
        },
        "work-that-couldnt-check-if-you-can-accept": {wire.REFUSAL: "CouldntRead"},
    }
    kinds = json.loads(json.dumps(rows_shown(every_kind(work[wire.WORK])), default=str))
    shown = {}
    for name, place in places.items():
        body = copy.deepcopy(read_body)
        body[wire.WORKS][0] |= {wire.PLACE: PLACE | place, wire.ENTRIES: kinds if not place else []}
        instance.replies(200, body)
        shown[name] = browser.get(path).text
    body = copy.deepcopy(read_body)
    body[wire.UNREAD] = [{wire.WORK: f"work-{why.name}", wire.WHY: why.name} for why in Unreadable]
    body[wire.WORKS][0][wire.VERSIONS][0] |= {wire.MAY_ANSWER: False, wire.REFUSAL: "CouldntRead"}
    instance.replies(200, body)
    shown["home-with-works-that-couldnt-be-read"] = browser.get(HOME_PATH).text
    shown["work-that-couldnt-check-if-you-can-answer"] = browser.get(path).text
    instance.replies(200, page_body(read_body) | {wire.PAGE: 2, wire.PAGES: 3})
    shown["home-page-2-of-3"] = browser.get(f"{HOME_PATH}?page=2").text
    instance.replies(503, {wire.TAKEN: "couldn't check"})
    for name, where in (("home", HOME_PATH), ("directives", DIRECTIVES_PATH)):
        response = browser.get(where)
        assert response.status_code == 503
        shown[f"error-{name}-couldnt-be-read"] = response.text
    return shown


@pytest.fixture
def pages_after_a_form(made_up, read_body, browser_on, placed):
    """The page after each form that wasn't taken, by why."""
    instance, browser = made_up
    [work] = read_body[wire.WORKS]
    [version] = work[wire.VERSIONS]
    work[wire.PLACE] = PLACE
    exposure = {wire.WORK: "a-notice", wire.SECRET: "a_key", wire.MEMBER: None}
    read_body[wire.EXPOSURES] = [exposure | {wire.TOLD: 1, wire.MARKED_BY: None}]
    instance.replies(200, read_body)
    path = work_path(work[wire.WORK])
    answers = f"{path}/versions/1/answer"
    answer = {FINGERPRINT: version[wire.FINGERPRINT], CHOICE: wire.APPROVE, REASON: ""}
    changed = answer | {FINGERPRINT: "sha256:" + "0" * 64}
    shown = {
        "not-a-form": browser.post(answers, {"another": "field"}),
        "too-long": browser.post(answers, b"x" * (MOST_BYTES + 1)),
        "from-another-page": browser.post(answers, answer, Origin="https://other.example.test"),
        "signed-out": browser.post(answers, answer, Cookie="none=none"),
        "the-version-changed": browser.post(answers, changed),
        "no-such-version": browser.post(f"{path}/versions/9/answer", answer),
        "the-work-moved-on": browser.post(f"{path}/rounds/9/acceptance", {"acceptance": "accept"}),
        "the-cancel-not-confirmed": browser.post(f"{path}/cancel", b"another=field"),
        "no-such-exposed-credential": browser.post(MARK_PATH, {EXPOSURE: work[wire.WORK]}),
    }
    instance.answers(503, {wire.TAKEN: "couldn't check"})
    shown["couldnt-tell-if-the-answer-was-recorded"] = browser.post(answers, answer)
    shown["couldnt-tell-if-the-cancel-was-recorded"] = browser.post(
        f"{path}/cancel", {"confirm": "yes"}
    )
    for refusal in Refusal:
        if refusal is not Refusal.LOGIN_REFUSED:
            instance.answers(400, {wire.TAKEN: "refused", wire.REFUSAL: refusal.name})
            name = refusal.name.lower().replace("_", "-")
            shown[f"refused-{name}"] = browser.post(answers, answer)
    instance.answers(400, {wire.TAKEN: "refused", wire.REFUSAL: Refusal.LOGIN_REFUSED.name})
    shown["refused-login"] = browser.post(answers, answer)
    for name, response in shown.items():
        assert response.status_code >= 400, name
    return {f"after-a-form-{name}": response.text for name, response in shown.items()}


@pytest.fixture
def pages_after_a_directives_form(real_browser):
    """The directives' page after each form that wasn't taken, by why."""
    member_record = Record()
    onboards(member_record)
    name = MemberName(client=BAKERY.name, name=SHOP)
    browser = real_browser(InMemoryRecord(), member_record)
    limit = {wire.MEMBER: SHOP, wire.VERSION_LIMIT: "react", wire.ANSWER: wire.SET}
    limit |= {wire.BELOW: "20.0.0", wire.CHANGES: "0"}
    directive = {wire.MEMBER: SHOP, wire.DIRECTIVE: WITHIN_ITS_MAJOR_VERSION.name}
    directive |= {wire.ANSWER: wire.SET, wire.CHANGES: "0"}
    shown = {
        "not-a-form": browser.post(CHANGE_PATH, {"another": "field"}),
        "no-such-member": browser.post(CHANGE_PATH, limit | {wire.MEMBER: "another"}),
        "changed-since": browser.post(CHANGE_PATH, directive),
        "not-a-version": browser.post(CHANGE_PATH, limit | {wire.BELOW: "twenty"}),
        "not-a-dependency": browser.post(CHANGE_PATH, limit | {wire.VERSION_LIMIT: "A B"}),
        "already-listed": browser.post(CHANGE_PATH, limit | {wire.VERSION_LIMIT: "left-pad"}),
    }
    member_record.unread.add(name)
    shown["couldnt-tell"] = browser.post(CHANGE_PATH, limit)
    for why, response in shown.items():
        assert response.status_code >= 400, why
    return {f"after-a-directives-form-{why}": response.text for why, response in shown.items()}


def named(door, name):
    """A page's name: the Warden's versions start with who they're for."""
    return f"warden-{name}" if door is WARDENS else name


@pytest.fixture
def pages_of_signing_in(change_manager, sign_out_goes_on, login_service, made_up_login_service):
    """The pages that signing in and out give, and the errors no page of its own answers, by name,
    each as the client meets it and as the Warden does."""

    def at(client):
        return Person(client, login_service, made_up_login_service)

    failing = failing_change_manager("made-up failure")

    # Stand-ins for a page that fails, and for one that declares a field, which none does today.
    @failing.get("/warden/boom")
    def boom():
        raise RuntimeError("made-up failure")

    @failing.get("/made-up")
    @failing.get("/warden/made-up")
    def made_up(number: int) -> int:
        return number

    shown = {}
    for door in (CLIENTS, WARDENS):
        under = "/warden" if door is WARDENS else ""
        here, elsewhere, broken = at(change_manager), at(sign_out_goes_on), client_of(failing)
        responses = {
            "refused": (403, here.comes_back(door, state="another")),
            "couldnt-be-checked": (503, here.comes_back(door, reply=(500, b""))),
            "no-page-at-this-address": (404, here.get(f"{under}/no-such-page")),
            "an-address-used-another-way": (405, here.post(door.home)),
            "a-request-that-couldnt-be-taken": (422, broken.get(f"{under}/made-up")),
            "something-went-wrong": (500, broken.get(f"{under}/boom")),
        }
        here.signs_in(door)
        another = {"Origin": "https://other.example.test"}
        responses["sign-out-refused"] = (403, here.post("/sign-out", **another))
        responses["signed-out"] = (200, here.post("/sign-out"))
        elsewhere.signs_in(door)
        responses["signed-out-and-on-to-the-login-service"] = (200, elsewhere.post("/sign-out"))
        for name, (status, response) in responses.items():
            assert response.status_code == status, name
            shown[named(door, f"sign-in-{name}")] = response.text
    warden = at(change_manager)
    for name, path in (("home", "/warden"), ("a-page", "/warden/works/any")):
        shown[f"warden-signed-out-{name}"] = warden.get(path).text
    return shown


@pytest.fixture
def sign_out_goes_on(parts, pending, sessions, caller, wardens):
    """Change Manager with the login service's end-session address set."""
    end_session = f"https://{LOGIN_HOST}/end-session/"
    return client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=dataclasses.replace(parts, end_session_address=end_session),
            pending=pending,
            sessions=sessions,
            caller=caller,
            wardens=wardens,
        )
    )


@pytest.fixture
def instance(read_body):
    """The made-up instance behind `change_manager`."""
    made_up = AnswersAfterReading()
    made_up.replies(200, read_body)
    return made_up


@pytest.fixture
def pages_with_typed_text(
    change_manager, instance, read_body, login_service, made_up_login_service
):
    """For each form with typed text, the page once the session has ended, the form opened again
    with the text in it, the page when it's refused, and the page when the form has gone, by
    name."""
    shown = {}
    for name, form in FORMS.items():
        person = Person(change_manager, login_service, made_up_login_service)
        body = form.body(read_body)
        instance.replies(200, body)
        said = "I'd rather wait until spring."
        fields = {
            field: said if typed == TYPED or (field, typed) == ("reason", ONE_LINE) else typed
            for field, typed in form.fields(body).items()
        }
        fields |= {"below": "5.1.0"} if "below" in fields else {}
        expired = person.post(form.action, fields)
        back = Seen(expired.text).form_to("/again")
        person.signs_in(form.door)
        opened = person.post(back["action"], back["fields"])
        called = named(form.door, f"typed-{name.replace(' ', '-').replace("'", '')}")
        shown[f"{called}-signed-out"] = (401, expired)
        shown[f"{called}-filled-in"] = (200, opened)
        instance.answers(400, {wire.TAKEN: "refused", wire.REFUSAL: Refusal.CANT_BE_KEPT.name})
        shown[f"{called}-not-taken"] = (409, person.post(form.action, fields))
        if wire.WORKS in body:
            instance.replies(200, without_the_form(body))
            shown[f"{called}-form-gone"] = (200, person.post(back["action"], back["fields"]))
    for name, (status, response) in shown.items():
        assert response.status_code == status, name
    return {name: response.text for name, (_status, response) in shown.items()}


@pytest.fixture
def pages(
    pages_that_read,
    pages_of_a_made_up_instance,
    pages_after_a_form,
    pages_after_a_directives_form,
    pages_of_signing_in,
    pages_with_typed_text,
):
    """Every page, by its name."""
    return (
        pages_that_read
        | pages_of_a_made_up_instance
        | pages_after_a_form
        | pages_after_a_directives_form
        | pages_of_signing_in
        | pages_with_typed_text
    )
