"""Rule 30, the acts' forms' part: what arrives is checked before anything is read or sent. The
request's origin, then the session, then the body, which must be the form with its box ticked; and
the work's record must be as the Warden saw it."""

import json
import time

import pytest

from sds.change_manager.act_text import CANT_ACT, COULDNT_CHECK, NOT_CONFIRMED
from sds.change_manager.page_text import MOVED_ON, NOTHING_RECORDED
from sds.change_manager.sign_in_parts import WARDENS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, WARDENS_SESSION_COOKIE
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.acts.conftest import FORM, Person
from tests.change_manager.conftest import WORK, AnswersAfterReading
from tests.change_manager.test_pages import Page, work_path
from tests.change_manager.test_reading import PLACE

ACTS = ["cancel", "close", "retry", "lift"]
SENT = {
    "cancel": (wire.CANCELS, {wire.WORK: WORK}),
    "close": (wire.CLOSES, {wire.WORK: WORK}),
    "retry": (wire.RETRIES, {wire.WORK: WORK, wire.ROUND: 1}),
    "lift": (wire.LIFTS, {wire.WORK: WORK, wire.ROUND: 1}),
}


@pytest.fixture
def instance(read_body):
    """The made-up instance, its work standing in round 1, which gives stored to an act."""
    read_body[wire.WORKS][0][wire.PLACE] = PLACE | {wire.ROUND: 1}
    made_up = AnswersAfterReading()
    made_up.replies(200, read_body)
    return made_up


@pytest.fixture(params=ACTS)
def act(request):
    return request.param


@pytest.fixture
def person(act, change_manager, sessions, wardens_sessions, token):
    """Whoever `act` is for, signed in."""
    ends = int(time.time()) + 600
    if act == "cancel":
        return Person(change_manager, f"{SESSION_COOKIE}={sessions.begin(token, ends)}", "")
    session = wardens_sessions.begin(token, ends)
    return Person(change_manager, f"{WARDENS_SESSION_COOKIE}={session}", "")


@pytest.fixture
def action(act):
    if act == "cancel":
        return f"{work_path()}/cancel"
    return f"{WARDENS_PATH}{work_path()}/seen/0/{act}"


def test_rule_30_an_act_confirmed_is_sent_once_with_the_work_and_the_round_seen(
    act, action, person, instance
):
    assert person.post(action).status_code == 303
    [(_method, url, _headers, body)] = instance.answers_sent()
    path, fields = SENT[act]
    assert url.endswith(path)
    assert json.loads(body) == fields


@pytest.mark.parametrize("origin", ["null", "https://elsewhere.example.test"])
def test_rule_30_an_act_from_another_origin_reads_and_sends_nothing(
    action, person, instance, origin
):
    assert person.post(action, Origin=origin).status_code == 403
    assert instance.sent == []


def test_rule_30_an_act_signed_out_reads_and_sends_nothing(action, change_manager, instance):
    response = change_manager.post(action, content="confirm=yes", headers=FORM)
    assert response.status_code == 401
    assert instance.sent == []


@pytest.mark.parametrize(
    "fields", [{}, {"confirm": "no"}, {"confirm": "yes", "round": "2"}, {"other": "yes"}]
)
def test_rule_30_an_act_that_isnt_confirmed_reads_and_sends_nothing(
    action, person, instance, fields
):
    response = person.post(action, fields)
    assert response.status_code == 400
    assert NOT_CONFIRMED in Page(response.text).text
    assert instance.sent == []


def test_rule_30_a_body_that_isnt_a_form_reads_and_sends_nothing(action, person, instance):
    assert person.post(action, **{"Content-Type": "application/json"}).status_code == 400
    assert instance.sent == []


@pytest.mark.parametrize("seen", ["1", "-1", "one", "00"])
@pytest.mark.parametrize("act", ["close", "retry", "lift"], indirect=True)
def test_rule_30_a_record_that_isnt_as_the_warden_saw_it_is_a_409_that_sends_nothing(
    act, person, instance, seen
):
    response = person.post(f"{WARDENS_PATH}{work_path()}/seen/{seen}/{act}")
    assert response.status_code == 409
    assert MOVED_ON in Page(response.text).text
    assert instance.answers_sent() == []


def test_rule_30_a_work_that_couldnt_be_read_is_a_503_that_sends_nothing(action, person, instance):
    instance.replies(503, {wire.TAKEN: Taken.COULDNT_CHECK.value})
    response = person.post(action)
    assert response.status_code == 503
    said = Page(response.text).text
    assert COULDNT_CHECK in said
    assert "nothing was" not in said.lower()
    assert instance.answers_sent() == []


def test_rule_30_an_act_on_no_work_is_a_404_that_sends_nothing(act, action, person, instance):
    response = person.post(action.replace(WORK, "work-made-up-never"))
    assert response.status_code == 404
    if act != "cancel":
        assert "nothing was sent" in Page(response.text).text
    assert instance.answers_sent() == []


def test_rule_30_a_refused_act_says_so_in_fixed_text(act, action, person, instance):
    refusal = Refusal[f"CANT_{act.upper()}"]
    instance.answers(400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: refusal.name})
    response = person.post(action)
    assert response.status_code == 409
    assert CANT_ACT[refusal] in Page(response.text).text


def test_rule_30_an_act_whose_answer_couldnt_be_read_is_sent_once_and_never_said_to_be_done(
    action, person, instance
):
    instance.answers(500, b"not json")
    response = person.post(action)
    assert response.status_code == 503
    assert COULDNT_CHECK in Page(response.text).text
    assert len(instance.answers_sent()) == 1


@pytest.mark.parametrize("when", ["the read", "the act"])
def test_rule_30_a_login_the_instance_refuses_ends_the_session(
    action, act, person, instance, sessions, wardens_sessions, when
):
    refused = {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    (instance.replies if when == "the read" else instance.answers)(400, refused)
    response = person.post(action)
    assert response.status_code == 403
    assert NOTHING_RECORDED in Page(response.text).text
    held = sessions if act == "cancel" else wardens_sessions
    assert held.token_of(person.headers["Cookie"].split("=", 1)[1]) is None


@pytest.mark.parametrize(
    ("refusal", "status", "said"),
    [
        (Refusal.LOGIN_REFUSED, 403, NOTHING_RECORDED),
        (Refusal.NOT_A_REQUEST, 409, "nothing was sent"),
        (Refusal.NO_SUCH_WORK, 404, "nothing was sent"),
    ],
)
@pytest.mark.parametrize("act", ["close", "retry", "lift"], indirect=True)
def test_rule_30_a_wardens_act_whose_read_is_refused_says_so_and_sends_nothing(
    action, person, instance, refusal, status, said
):
    instance.replies(400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: refusal.name})
    response = person.post(action)
    assert response.status_code == status
    assert said in Page(response.text).text
    assert instance.answers_sent() == []
