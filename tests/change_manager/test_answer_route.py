"""Change Manager's answer route: the `Origin` check before anything, the session before the body,
the body read under its cap as a form, then the record read again and the answer sent only when the
posted fingerprint is the version's. Each answer the instance gives has its page and status, and a
page that says the answer wasn't taken gives the posted reason back, escaped. The last test is step
5's "done when", through the real instance.

Where a test must show what the route read of the body, it calls the application itself, with a
`receive` that counts each part of the body it hands over, since the test client hands over the
whole body at once."""

import asyncio
import json
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import pytest

from sds.change_manager.answer_form import CHOICE, FINGERPRINT, MOST_BYTES, REASON
from sds.change_manager.application import change_manager_application
from sds.change_manager.page_text import CANT_TELL, REFUSED
from sds.change_manager.pages import PAGE_HEADERS, escaped
from sds.change_manager.sign_in_parts import SIGN_IN_PATH, WORKS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, STATE_COOKIE
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer, Answered
from sds.record.samples import VERSION
from tests.change_manager.conftest import (
    BUILD,
    CALLBACK_PATH,
    CHANGE_MANAGER_BASE,
    WORK,
    AnswersAfterReading,
    client_of,
)
from tests.identity_and_secrets.conftest import LOGIN

LIFETIME = 600
FORM = "application/x-www-form-urlencoded"
ANSWER_PATH = f"{WORKS_PATH}/{WORK}/versions/1/answer"
OWN = {"Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM}


@pytest.fixture
def instance(read_body):
    """The made-up instance, giving the read's body to a read and stored to an answer."""
    made_up = AnswersAfterReading()
    made_up.replies(200, read_body)
    return made_up


@pytest.fixture
def session(sessions, token):
    return sessions.begin(token, int(time.time()) + LIFETIME)


def fingerprint_of_the_read(read_body):
    return read_body[wire.WORKS][0][wire.VERSIONS][0][wire.FINGERPRINT]


@pytest.fixture
def posted(change_manager, session, read_body):
    """A POST of the answer form, with `fields` (the read's fingerprint and approve, unless given),
    the session, and Change Manager's own origin, unless `headers` says otherwise."""

    def post(fields=None, headers=None, path=ANSWER_PATH, content=None, cookie=session):
        if fields is None:
            fields = {FINGERPRINT: fingerprint_of_the_read(read_body), CHOICE: wire.APPROVE}
        body = urlencode(fields).encode() if content is None else content
        sent_headers = dict(OWN if headers is None else headers)
        if cookie is not None:
            sent_headers["Cookie"] = f"{SESSION_COOKIE}={cookie}"
        change_manager.cookies.clear()
        return change_manager.post(path, content=body, headers=sent_headers)

    return post


def called(application, headers, chunks, path=ANSWER_PATH):
    """A POST to the application itself, its body handed over in `chunks`. Gives the status, the
    page, and how many chunks the application asked for."""
    asked = 0
    sent = []

    async def receive():
        nonlocal asked
        if asked == len(chunks):
            return {"type": "http.disconnect"}
        asked += 1
        return {"type": "http.request", "body": chunks[asked - 1], "more_body": asked < len(chunks)}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(name.lower().encode(), value.encode()) for name, value in headers.items()],
        "server": ("change-manager.example.test", 443),
        "client": ("made-up-client", 50000),
    }
    asyncio.run(application(scope, receive, send))
    [start] = [message for message in sent if message["type"] == "http.response.start"]
    page = b"".join(message.get("body", b"") for message in sent if "body" in message)
    return start["status"], page.decode(), asked


def with_cookie(session):
    return {**OWN, "Cookie": f"{SESSION_COOKIE}={session}"}


# The order: the origin, the session, then the body.


@pytest.mark.parametrize(
    "origin", [None, "null", "https://elsewhere.example.test"], ids=["absent", "null", "another"]
)
def test_a_request_from_another_origin_is_a_403_that_reads_no_body_and_sends_nothing(
    change_manager, instance, session, origin
):
    headers = with_cookie(session)
    del headers["Origin"]
    if origin is not None:
        headers["Origin"] = origin
    status, page, asked = called(change_manager.app, headers, [b"made=up"])
    assert status == 403
    assert asked == 0
    assert instance.sent == []
    assert page.strip()


def test_the_origin_is_judged_before_the_session(change_manager, instance):
    headers = {"Origin": "https://elsewhere.example.test", "Content-Type": FORM}
    status, _page, asked = called(change_manager.app, headers, [b"made=up"])
    assert status == 403
    assert asked == 0
    assert instance.sent == []


def test_an_answer_routes_page_has_the_page_headers(posted):
    response = posted(headers={"Origin": "https://elsewhere.example.test", "Content-Type": FORM})
    assert response.status_code == 403
    headers = {name.lower(): value for name, value in response.headers.items()}
    assert {name.lower(): value for name, value in PAGE_HEADERS.items()}.items() <= headers.items()


@pytest.mark.parametrize("cookie", [None, "made-up-unknown-session"])
def test_a_signed_out_request_is_a_401_that_reads_no_more_than_the_cap_and_sends_nothing(
    change_manager, instance, cookie
):
    headers = dict(OWN)
    if cookie is not None:
        headers["Cookie"] = f"{SESSION_COOKIE}={cookie}"
    chunk = b"a" * (MOST_BYTES // 2 + 1)
    status, page, asked = called(change_manager.app, headers, [chunk] * 4)
    assert (status, asked) == (401, 2)
    assert instance.sent == []
    assert SIGN_IN_PATH in page


def test_a_body_over_the_cap_is_refused_while_its_read(change_manager, instance, session):
    chunk = b"a" * (MOST_BYTES // 2 + 1)
    status, _page, asked = called(change_manager.app, with_cookie(session), [chunk] * 4)
    assert status == 413
    assert asked == 2
    assert instance.sent == []


def test_a_body_at_the_cap_is_read(change_manager, instance, session, read_body):
    fields = urlencode({FINGERPRINT: fingerprint_of_the_read(read_body), CHOICE: wire.APPROVE})
    body = f"{fields}&{REASON}=".encode()
    body += b"a" * (MOST_BYTES - len(body))
    status, _page, _asked = called(change_manager.app, with_cookie(session), [body])
    assert status == 303
    [(_method, _url, _headers, sent)] = instance.answers_sent()
    assert sent is not None


# The form.


@pytest.mark.parametrize(
    "content_type", [None, "text/plain", "multipart/form-data; boundary=x", "application/json"]
)
def test_a_body_that_isnt_a_url_encoded_form_is_a_400_and_sends_nothing(
    posted, instance, content_type
):
    headers = {"Origin": CHANGE_MANAGER_BASE}
    if content_type is not None:
        headers["Content-Type"] = content_type
    response = posted(headers=headers)
    assert response.status_code == 400
    assert instance.sent == []


@pytest.mark.parametrize(
    "content",
    [
        b"fingerprint=\xff&choice=approve",
        b"fingerprint=%FF&choice=approve",
        b"fingerprint=a&choice=approve&choice=approve",
        b"fingerprint=a&choice=approve&made_up=1",
        b"fingerprint=a&choice=approve&reason=x&reason=y",
        b"fingerprint=a&choice=accept",
        b"fingerprint=a&choice=APPROVE",
        b"choice=approve",
        b"fingerprint=a",
        b"fingerprint=a&choice",
        b"fingerprint=a&&choice=approve",
        b"",
    ],
)
def test_a_form_that_isnt_an_answer_is_a_400_and_sends_nothing(posted, instance, content):
    response = posted(content=content)
    assert response.status_code == 400
    assert instance.sent == []


def test_a_form_type_with_a_utf_8_charset_is_a_form(posted, instance):
    response = posted(headers={**OWN, "Content-Type": f"{FORM}; charset=UTF-8"})
    assert response.status_code == 303


@pytest.mark.parametrize(
    "parameters", ["; charset=iso-8859-1", "; made=up", "; charset=utf-8; x=y"]
)
def test_a_form_type_with_another_charset_or_parameter_is_a_400(posted, instance, parameters):
    response = posted(headers={**OWN, "Content-Type": f"{FORM}{parameters}"})
    assert response.status_code == 400
    assert instance.sent == []


# The read again, and the one fingerprint.


def test_a_posted_fingerprint_that_isnt_the_versions_is_a_409_and_sends_no_answer(posted, instance):
    response = posted({FINGERPRINT: wire.FINGERPRINT_PREFIX + "0" * 64, CHOICE: wire.APPROVE})
    assert response.status_code == 409
    assert [method for method, _url, _headers, _body in instance.sent] == ["GET"]


@pytest.mark.parametrize(
    "path",
    [
        f"{WORKS_PATH}/made-up-no-such-work/versions/1/answer",
        f"{WORKS_PATH}/{WORK}/versions/2/answer",
        f"{WORKS_PATH}/{WORK}/versions/one/answer",
    ],
)
def test_an_answer_to_a_version_the_read_doesnt_hold_is_a_404_and_sends_no_answer(
    posted, instance, path
):
    response = posted(path=path)
    assert response.status_code == 404
    assert instance.answers_sent() == []


@pytest.mark.parametrize(
    ("status", "body"), [(503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), (500, b"not json")]
)
def test_a_read_again_that_couldnt_check_is_a_503_and_sends_no_answer(
    posted, instance, status, body
):
    instance.replies(status, body)
    response = posted()
    assert response.status_code == 503
    assert CANT_TELL in Page(response.text).text
    assert instance.answers_sent() == []


# The instance's answer.


def test_an_answer_to_a_work_that_couldnt_be_read_is_a_503_and_sends_no_answer(
    posted, instance, read_body
):
    unread = {wire.WORK: "made-up-unread", wire.WHY: "ENTRIES"}
    instance.replies(200, read_body | {wire.UNREAD: [unread]})
    response = posted(path=f"{WORKS_PATH}/made-up-unread/versions/1/answer")
    assert response.status_code == 503
    assert escaped(CANT_TELL) in response.text
    assert instance.answers_sent() == []


def test_a_stored_answer_is_a_303_to_the_works_page(posted, instance, read_body):
    response = posted({FINGERPRINT: fingerprint_of_the_read(read_body), CHOICE: wire.REFUSE})
    assert response.status_code == 303
    assert response.headers["location"] == f"{WORKS_PATH}/{quote(WORK, safe='')}"
    [(method, _url, _headers, body)] = instance.answers_sent()
    assert method == "POST"
    assert b'"refuse"' in body


def test_a_work_named_like_an_answers_path_is_answered_by_its_own_name(posted, instance, read_body):
    work = "made-up/versions/1/answer"
    read_body[wire.WORKS][0][wire.WORK] = work
    instance.replies(200, read_body)
    response = posted(path=f"{WORKS_PATH}/{quote(work, safe='')}/versions/1/answer")
    assert response.status_code == 303
    [(_method, _url, _headers, body)] = instance.answers_sent()
    assert json.loads(body)[wire.WORK] == work


def test_a_blank_reason_is_sent_as_none_and_a_reason_as_given(posted, instance, read_body):
    fingerprint = fingerprint_of_the_read(read_body)
    posted({FINGERPRINT: fingerprint, CHOICE: wire.APPROVE, REASON: "  "})
    posted({FINGERPRINT: fingerprint, CHOICE: wire.APPROVE, REASON: "Not this month, é."})
    sent = [json.loads(body) for _method, _url, _headers, body in instance.answers_sent()]
    assert [one[wire.REASON] for one in sent] == [None, "Not this month, é."]


def test_every_refusal_has_fixed_text_and_a_status():
    assert set(REFUSED) == set(Refusal)
    for refusal, (status, text) in REFUSED.items():
        assert status == (403 if refusal is Refusal.LOGIN_REFUSED else 409)
        assert text.strip()
        assert refusal.name not in text


@pytest.mark.parametrize("refusal", [one for one in Refusal if one is not Refusal.LOGIN_REFUSED])
def test_a_refused_answer_names_its_refusal_in_fixed_text(
    posted, instance, sessions, session, refusal
):
    instance.answers(400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: refusal.name})
    response = posted()
    status, text = REFUSED[refusal]
    assert response.status_code == status
    assert text in Page(response.text).text
    assert refusal.name not in response.text
    assert sessions.token_of(session) is not None


@pytest.mark.parametrize("when", ["read again", "answer"])
def test_a_login_the_instance_refuses_ends_the_session_and_clears_its_cookie(
    posted, instance, sessions, session, when
):
    refused = {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    if when == "read again":
        instance.replies(400, refused)
    else:
        instance.answers(400, refused)
    response = posted()
    assert response.status_code == 403
    assert sessions.token_of(session) is None
    cleared = [one for one in response.headers.get_list("set-cookie") if SESSION_COOKIE in one]
    assert cleared != []
    assert all("Max-Age=0" in one for one in cleared)
    assert SIGN_IN_PATH in response.text


@pytest.mark.parametrize(
    ("status", "body"), [(503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), (500, b"not json")]
)
def test_an_answer_that_couldnt_check_is_a_503_that_says_it_wasnt_recorded_and_is_sent_once(
    posted, instance, status, body
):
    instance.answers(status, body)
    response = posted()
    assert response.status_code == 503
    assert CANT_TELL in Page(response.text).text
    assert len(instance.answers_sent()) == 1


@pytest.mark.parametrize(
    "reply",
    [
        (200, {wire.TAKEN: Taken.STORED.value}),
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.A_SECRET.name}),
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}),
        (503, {wire.TAKEN: Taken.COULDNT_CHECK.value}),
    ],
)
def test_the_posted_reason_is_only_in_a_page_that_says_it_wasnt_taken_and_escaped(
    posted, instance, read_body, reply
):
    reason = "made-up-reason-<marker>-1"
    instance.answers(*reply)
    response = posted(
        {FINGERPRINT: fingerprint_of_the_read(read_body), CHOICE: wire.REFUSE, REASON: reason}
    )
    assert "made-up-reason" not in str(response.headers)
    assert reason not in response.text
    assert (escaped(reason) in response.text) is (response.status_code != 303)


# Step 5's "done when": a person signed in at the login service approves one proposal version, and
# the record holds the approval as that person's, tied to the fingerprint the page showed.


class Form(HTMLParser):
    """The answer form on a work's page: its action, and each input by name."""

    def __init__(self, text):
        super().__init__()
        self.action = None
        self.inputs = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "form" and (attributes.get("action") or "").endswith("/answer"):
            self.action = attributes["action"]
            self.inputs = []
        elif tag in {"input", "textarea"} and self.action is not None:
            self.inputs.append(attributes)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.texts = []
        self.feed(text)

    def handle_data(self, data):
        self.texts.append(data)

    @property
    def text(self):
        return " ".join(" ".join(self.texts).split())


def test_done_when_a_signed_in_person_approves_and_the_record_holds_it_as_theirs(
    parts,
    wardens,
    pending,
    sessions,
    real_caller_checking_logins,
    at_decide,
    record,
    made_up_login_service,
    login_service,
):
    work = "work-made-up-to-approve"
    at_decide(work, VERSION)
    client = client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=real_caller_checking_logins,
            wardens=wardens,
        )
    )
    started = client.get(SIGN_IN_PATH)
    location = started.headers["location"]
    query = parse_qs(urlsplit(location).query)
    state, nonce = query["state"][0], query["nonce"][0]
    made_up_login_service.gives_token(login_service.token(login_service.claims(nonce=nonce)))
    signed_in = client.get(
        CALLBACK_PATH,
        params={"state": state, "code": "made-up-code-1"},
        headers={"Cookie": f"{STATE_COOKIE}={started.cookies[STATE_COOKIE]}"},
    )
    assert signed_in.status_code == 303
    session = signed_in.cookies[SESSION_COOKIE]
    cookie = {"Cookie": f"{SESSION_COOKIE}={session}"}
    client.cookies.clear()

    page = client.get(f"{WORKS_PATH}/{quote(work, safe='')}", headers=cookie)
    assert page.status_code == 200
    form = Form(page.text)
    [shown] = [given["value"] for given in form.inputs if given["name"] == FINGERPRINT]
    fields = {shown_input["name"] for shown_input in form.inputs}
    assert fields == {FINGERPRINT, CHOICE, REASON}
    body = urlencode({FINGERPRINT: shown, CHOICE: wire.APPROVE, REASON: ""})
    answered = client.post(
        form.action,
        content=body.encode(),
        headers={**cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM},
    )

    assert answered.status_code == 303
    [entry] = [entry for entry in record.entries(work) if type(entry) is Answered]
    assert entry.by == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)
    assert entry.answer is Answer.APPROVE
    assert entry.number == 1
    assert wire.FINGERPRINT_PREFIX + entry.fingerprint.sha256 == shown
