"""Change Manager's acceptance route, in the answer route's order: the `Origin` before anything, the
session before the body, the body read under its cap as an acceptance form, then the record read
again, the work by name, and the posted round checked against the one it stands in before anything
is sent. Each answer the instance gives has its page and status. The instance judges whether the
client may accept; the route doesn't."""

import json
import time
from urllib.parse import quote, urlencode

import pytest

from sds.change_manager.acceptance_form import ACCEPTANCE
from sds.change_manager.answer_form import MOST_BYTES, REASON
from sds.change_manager.page_text import MOVED_ON, NO_SUCH_WORK, NOT_RECORDED, REFUSED
from sds.change_manager.pages import PAGE_HEADERS
from sds.change_manager.sign_in_parts import SIGN_IN_PATH, WORKS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.acceptance.conftest import AT_THE_GATE
from tests.change_manager.conftest import CHANGE_MANAGER_BASE, WORK, AnswersAfterReading
from tests.change_manager.test_answer_route import FORM, OWN, Page, called, with_cookie

ACCEPTANCE_PATH = f"{WORKS_PATH}/{WORK}/rounds/1/acceptance"
ACCEPTED = {ACCEPTANCE: wire.ACCEPT}
STORED = (200, {wire.TAKEN: Taken.STORED.value})


@pytest.fixture
def read_body(read_body):
    """The read's body, its one work waiting at Verify in round 1 for the client's acceptance."""
    read_body[wire.WORKS][0][wire.PLACE] = dict(AT_THE_GATE)
    return read_body


@pytest.fixture
def instance(read_body):
    made_up = AnswersAfterReading()
    made_up.replies(200, read_body)
    return made_up


@pytest.fixture
def session(sessions, token):
    return sessions.begin(token, int(time.time()) + 600)


@pytest.fixture
def posted(change_manager, session):
    """A POST of the acceptance form, with `fields` (accept, unless given), the session, and Change
    Manager's own origin, unless `headers` says otherwise."""

    def post(fields=ACCEPTED, headers=None, path=ACCEPTANCE_PATH, content=None, cookie=session):
        body = urlencode(fields).encode() if content is None else content
        sent_headers = dict(OWN if headers is None else headers)
        if cookie is not None:
            sent_headers["Cookie"] = f"{SESSION_COOKIE}={cookie}"
        change_manager.cookies.clear()
        return change_manager.post(path, content=body, headers=sent_headers)

    return post


def acceptances_sent(instance):
    return [json.loads(body) for _method, _url, _headers, body in instance.answers_sent()]


# The order: the origin, the session, then the body.


@pytest.mark.parametrize(
    "origin", [None, "null", "https://elsewhere.example.test"], ids=["absent", "null", "another"]
)
def test_a_request_from_another_origin_is_a_403_that_reads_nothing(
    change_manager, instance, session, origin
):
    headers = with_cookie(session)
    del headers["Origin"]
    if origin is not None:
        headers["Origin"] = origin
    status, _page, asked = called(
        change_manager.app, headers, [b"acceptance=accept"], ACCEPTANCE_PATH
    )
    assert (status, asked) == (403, 0)
    assert instance.sent == []


def test_the_origin_is_judged_before_the_session(change_manager, instance):
    headers = {"Origin": "https://elsewhere.example.test", "Content-Type": FORM}
    status, _page, asked = called(
        change_manager.app, headers, [b"acceptance=accept"], ACCEPTANCE_PATH
    )
    assert (status, asked) == (403, 0)
    assert instance.sent == []


def test_the_routes_page_has_the_page_headers(posted):
    response = posted(headers={"Origin": "https://elsewhere.example.test", "Content-Type": FORM})
    headers = {name.lower(): value for name, value in response.headers.items()}
    assert {name.lower(): value for name, value in PAGE_HEADERS.items()}.items() <= headers.items()


@pytest.mark.parametrize("cookie", [None, "made-up-unknown-session"])
def test_a_signed_out_request_is_a_401_that_reads_no_body(change_manager, instance, cookie):
    headers = dict(OWN)
    if cookie is not None:
        headers["Cookie"] = f"{SESSION_COOKIE}={cookie}"
    status, page, asked = called(
        change_manager.app, headers, [b"acceptance=accept"], ACCEPTANCE_PATH
    )
    assert (status, asked) == (401, 0)
    assert instance.sent == []
    assert SIGN_IN_PATH in page


@pytest.mark.parametrize("content_type", [None, "text/plain", "application/json"])
def test_a_body_that_isnt_a_url_encoded_form_is_a_400(posted, instance, content_type):
    headers = {"Origin": CHANGE_MANAGER_BASE}
    if content_type is not None:
        headers["Content-Type"] = content_type
    assert posted(headers=headers).status_code == 400
    assert instance.sent == []


def test_a_body_over_the_cap_is_refused_while_its_read(change_manager, instance, session):
    chunk = b"a" * (MOST_BYTES // 2 + 1)
    status, _page, asked = called(
        change_manager.app, with_cookie(session), [chunk] * 4, ACCEPTANCE_PATH
    )
    assert (status, asked) == (413, 2)
    assert instance.sent == []


@pytest.mark.parametrize(
    "content",
    [b"acceptance=accept&reason=it%27s+right", b"acceptance=approve", b"choice=approve", b""],
)
def test_a_body_that_isnt_an_acceptance_form_is_a_400(posted, instance, content):
    assert posted(content=content).status_code == 400
    assert instance.sent == []


# The read again, the work, and the round.


@pytest.mark.parametrize(
    ("status", "body"), [(503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), (500, b"not json")]
)
def test_a_read_again_that_couldnt_check_is_a_503_and_sends_nothing(posted, instance, status, body):
    instance.replies(status, body)
    response = posted()
    assert response.status_code == 503
    assert NOT_RECORDED in Page(response.text).text
    assert instance.answers_sent() == []


def test_a_work_the_read_doesnt_hold_is_a_404(posted, instance):
    response = posted(path=f"{WORKS_PATH}/made-up-no-such-work/rounds/1/acceptance")
    assert response.status_code == 404
    assert NO_SUCH_WORK in Page(response.text).text
    assert instance.answers_sent() == []


@pytest.mark.parametrize("round", ["2", "0", "one", "01x", "١", "+1", "1" * 5000])
def test_a_round_the_work_doesnt_stand_in_is_a_409_that_sends_nothing(posted, instance, round):
    response = posted(path=f"{WORKS_PATH}/{WORK}/rounds/{quote(round)}/acceptance")
    assert response.status_code == 409
    assert MOVED_ON in Page(response.text).text
    assert [method for method, _url, _headers, _body in instance.sent] == ["GET"]


def test_work_not_in_the_flow_is_a_409_that_sends_nothing(posted, instance, read_body):
    read_body[wire.WORKS][0][wire.PLACE] = None
    instance.replies(200, read_body)
    assert posted().status_code == 409
    assert instance.answers_sent() == []


def test_the_round_is_checked_after_the_read_and_before_the_send(posted, instance, read_body):
    read_body[wire.WORKS][0][wire.PLACE][wire.ROUND] = 2
    instance.replies(200, read_body)
    assert posted().status_code == 409
    assert [method for method, _url, _headers, _body in instance.sent] == ["GET"]
    assert posted(path=f"{WORKS_PATH}/{WORK}/rounds/2/acceptance").status_code == 303
    assert [one[wire.ROUND] for one in acceptances_sent(instance)] == [2]


def test_the_send_isnt_gated_on_whether_the_read_says_the_client_may_accept(
    posted, instance, read_body
):
    read_body[wire.WORKS][0][wire.PLACE] |= {wire.MAY_ACCEPT: False, wire.REFUSAL: "ANSWERED"}
    instance.replies(200, read_body)
    instance.answers(400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: "CANT_ACCEPT"})
    response = posted()
    assert response.status_code == REFUSED[Refusal.CANT_ACCEPT][0]
    assert len(instance.answers_sent()) == 1


# The instance's answer.


@pytest.mark.parametrize(
    ("fields", "sent"),
    [
        (ACCEPTED, {wire.ANSWER: wire.ACCEPT, wire.REASON: None}),
        ({ACCEPTANCE: wire.NOT_ACCEPT}, {wire.ANSWER: wire.NOT_ACCEPT, wire.REASON: None}),
        (
            {ACCEPTANCE: wire.NOT_ACCEPT, REASON: "  "},
            {wire.ANSWER: wire.NOT_ACCEPT, wire.REASON: None},
        ),
        (
            {ACCEPTANCE: wire.NOT_ACCEPT, REASON: "Not this, é."},
            {wire.ANSWER: wire.NOT_ACCEPT, wire.REASON: "Not this, é."},
        ),
    ],
)
def test_a_stored_acceptance_is_a_303_to_the_works_page(posted, instance, fields, sent):
    response = posted(fields)
    assert response.status_code == 303
    assert response.headers["location"] == f"{WORKS_PATH}/{quote(WORK, safe='')}"
    assert acceptances_sent(instance) == [{wire.WORK: WORK, wire.ROUND: 1, **sent}]


def test_a_double_submit_sends_twice_and_is_a_303_both_times(posted, instance):
    assert [posted().status_code, posted().status_code] == [303, 303]
    assert len(instance.answers_sent()) == 2


def test_a_work_named_like_an_acceptances_path_is_accepted_by_its_own_name(
    posted, instance, read_body
):
    work = "made-up/rounds/1/acceptance"
    read_body[wire.WORKS][0][wire.WORK] = work
    instance.replies(200, read_body)
    response = posted(path=f"{WORKS_PATH}/{quote(work, safe='')}/rounds/1/acceptance")
    assert response.status_code == 303
    [sent] = acceptances_sent(instance)
    assert sent[wire.WORK] == work


@pytest.mark.parametrize("refusal", [one for one in Refusal if one is not Refusal.LOGIN_REFUSED])
def test_a_refused_acceptance_names_its_refusal_in_fixed_text(
    posted, instance, sessions, session, refusal
):
    instance.answers(400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: refusal.name})
    response = posted()
    status, text = REFUSED[refusal]
    assert response.status_code == status
    assert text in Page(response.text).text
    assert refusal.name not in response.text
    assert sessions.token_of(session) is not None


def test_cant_accept_has_its_own_text():
    assert REFUSED[Refusal.CANT_ACCEPT][1] != REFUSED[Refusal.NOT_AN_ANSWER][1]
    assert "accept" in REFUSED[Refusal.CANT_ACCEPT][1]


@pytest.mark.parametrize("when", ["read again", "acceptance"])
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


@pytest.mark.parametrize(
    ("status", "body"), [(503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), (500, b"not json")]
)
def test_an_acceptance_that_couldnt_check_is_a_503_and_is_sent_once(posted, instance, status, body):
    instance.answers(status, body)
    response = posted()
    assert response.status_code == 503
    assert NOT_RECORDED in Page(response.text).text
    assert len(instance.answers_sent()) == 1
