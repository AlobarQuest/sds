"""Change Manager's pages, against the made-up instance: the client's works, one work's page with
its proposal versions and what happened, and the answer form only where the client may answer.
Signed out, the home page links to the sign-in, and a work's page is a 401 that reads nothing. A
read that couldn't check is a 503, never an empty list or a 404. A login the instance refuses ends
the session. Every value from the read is escaped."""

import copy
import time
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

import pytest

from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.own_pages import link_to
from sds.change_manager.page_text import (
    CANT_ACCEPT_NOT_SHOWN,
    CANT_ACCEPT_TEXT,
    CANT_ANSWER_OTHERWISE,
    CANT_ANSWER_TEXT,
    IS_CANCELLED,
    IS_CLOSED,
    IS_STOPPED,
    PART_LABELS,
    THE_CLIENTS_INSTANCE,
    UNREAD_OTHERWISE,
    UNREAD_TEXT,
    WORK_COULDNT_BE_READ,
)
from sds.change_manager.pages import PAGE_HEADERS
from sds.change_manager.sign_in_parts import (
    DIRECTIVES_PATH,
    HOME_PATH,
    SIGN_IN_PATH,
    SIGN_OUT_PATH,
    WORKS_PATH,
)
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.decide.answering import CantAnswer
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance.web import wire
from sds.instance.web.may_do import the_client_may
from sds.instance.web.record_reply import work_reply
from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import FACTS_WORK
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.place import where_it_stands
from sds.propose.proposal_version import PARTS, encoding_of
from sds.record.member_entries import MemberName
from sds.record.read_the_record import ShownWork, Unreadable
from tests.change_manager.conftest import INSTANCE_URL, WORK
from tests.orchestrator.second_close.conftest import Ending

LIFETIME = 600
MARKED = "made-up <b>\"marked\" & 'quoted'</b>"


class Page(HTMLParser):
    """A page's links, forms with their inputs, and its text."""

    def __init__(self, text):
        super().__init__()
        self.links = []
        self.forms = []
        self.texts = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "a":
            self.links.append(attributes["href"])
        elif tag == "form":
            self.forms.append({"action": attributes["action"], "inputs": []})
        elif tag in {"input", "textarea"}:
            self.forms[-1]["inputs"].append(attributes)

    def handle_data(self, data):
        self.texts.append(data)

    @property
    def text(self):
        return " ".join(" ".join(self.texts).split())

    def answer_forms(self):
        return [form for form in self.forms if form["action"] != SIGN_OUT_PATH]


@pytest.fixture
def session(sessions, token):
    """A session holding the person's token, by its id."""
    return sessions.begin(token, int(time.time()) + LIFETIME)


def got(change_manager, path, session=None):
    change_manager.cookies.clear()
    headers = {} if session is None else {"Cookie": f"{SESSION_COOKIE}={session}"}
    return change_manager.get(path, headers=headers)


def work_path(work=WORK):
    return f"{WORKS_PATH}/{quote(work, safe='')}"


def the_version(read_body):
    return read_body[wire.WORKS][0][wire.VERSIONS][0]


def assert_page_headers(response):
    headers = {name.lower(): value for name, value in response.headers.items()}
    assert {name.lower(): value for name, value in PAGE_HEADERS.items()}.items() <= headers.items()
    assert headers["content-type"] == "text/html; charset=utf-8"


# Signed out.


def test_signed_out_home_is_a_page_with_a_sign_in_link_and_nothing_else(change_manager, instance):
    response = got(change_manager, HOME_PATH)
    assert response.status_code == 200
    page = Page(response.text)
    assert page.links == [SIGN_IN_PATH]
    assert page.forms == []
    assert instance.sent == []
    assert_page_headers(response)


@pytest.mark.parametrize("cookie", [None, "made-up-unknown-session"])
@pytest.mark.parametrize("work", [WORK, "made-up-no-such-work"])
def test_signed_out_a_works_page_is_a_401_with_a_sign_in_link_and_reads_nothing(
    change_manager, instance, read_body, cookie, work
):
    instance.replies(200, read_body)
    response = got(change_manager, work_path(work), cookie)
    assert response.status_code == 401
    [link] = Page(response.text).links
    assert link == f"{SIGN_IN_PATH}?back={work_path(work)}"
    assert instance.sent == []
    assert_page_headers(response)


def test_an_ended_session_is_signed_out(change_manager, instance, session, wall_clock):
    wall_clock.now = time.time() + LIFETIME + 1
    assert got(change_manager, work_path(), session).status_code == 401
    assert Page(got(change_manager, HOME_PATH, session).text).links == [SIGN_IN_PATH]
    assert instance.sent == []


# Signed in: the works.


def test_signed_in_home_lists_the_clients_works_each_linked_to_its_page(
    change_manager, instance, read_body, session, token
):
    other = copy.deepcopy(read_body[wire.WORKS][0])
    other[wire.WORK] = "made-up-work-2"
    read_body[wire.WORKS].append(other)
    instance.replies(200, read_body)
    response = got(change_manager, HOME_PATH, session)
    assert response.status_code == 200
    page = Page(response.text)
    both = [work_path(WORK), work_path("made-up-work-2")]
    # Both wait, so each is in the waiting list, which comes first, and in its place.
    assert page.links == [*both, DIRECTIVES_PATH, *both]
    assert [form["action"] for form in page.forms] == [SIGN_OUT_PATH]
    [(method, url, headers, _body)] = instance.sent
    assert (method, url) == ("GET", f"{INSTANCE_URL}{wire.RECORD}?{wire.PAGE}=1")
    assert headers["Authorization"] == f"Bearer {token.reveal()}"
    assert_page_headers(response)


def test_signed_in_home_with_no_works_says_so(change_manager, instance, session):
    instance.replies(
        200, {wire.WORKS: [], wire.UNREAD: [], wire.ONBOARDINGS: [], wire.EXPOSURES: []}
    )
    response = got(change_manager, HOME_PATH, session)
    assert response.status_code == 200
    assert [link for link in Page(response.text).links if link.startswith(WORKS_PATH)] == []


def test_unread_works_are_listed_as_unread_with_fixed_text(
    change_manager, instance, read_body, session
):
    read_body[wire.UNREAD] = [
        {wire.WORK: "made-up-unread-1", wire.WHY: Unreadable.ENTRIES.name},
        {wire.WORK: "made-up-unread-2", wire.WHY: "MADE_UP_WHY"},
    ]
    instance.replies(200, read_body)
    response = got(change_manager, HOME_PATH, session)
    text = Page(response.text).text
    assert "made-up-unread-1" in text
    assert UNREAD_TEXT[Unreadable.ENTRIES.name] in text
    assert UNREAD_OTHERWISE in text
    assert "MADE_UP_WHY" not in text
    assert Page(response.text).links == [work_path(), DIRECTIVES_PATH, work_path()]


def test_every_unreadable_has_fixed_text():
    assert set(UNREAD_TEXT) == {why.name for why in Unreadable}


# Signed in: one work's page.


def test_a_works_page_shows_each_part_under_its_label_and_the_fingerprint(
    change_manager, instance, read_body, session
):
    version = the_version(read_body)
    instance.replies(200, read_body)
    response = got(change_manager, work_path(), session)
    assert response.status_code == 200
    text = Page(response.text).text
    for part in PARTS:
        assert PART_LABELS[part] in text
    assert " ".join(version[wire.CONTENT]["restatement"].split()) in text
    assert version[wire.FINGERPRINT] in text
    assert_page_headers(response)


def test_a_works_page_shows_each_setting_s_name_and_value_under_its_label(
    change_manager, instance, read_body, session
):
    # The caller checks a version's fingerprint against its content, so the content is given its
    # own.
    version = the_version(read_body)
    content = version[wire.CONTENT]
    content["may_touch"] = [*content["may_touch"], ["a named setting", "THEME_zq4"]]
    content["settings"] = [
        {"name": "THEME_zq4", "value": "dark_zq5"},
        {"name": "PAGE_SIZE", "value": "50_zq6"},
    ]
    version[wire.FINGERPRINT] = (
        wire.FINGERPRINT_PREFIX + fingerprint_of(encoding_of(content)).sha256
    )
    instance.replies(200, read_body)
    response = got(change_manager, work_path(), session)
    assert response.status_code == 200
    text = Page(response.text).text
    assert PART_LABELS["settings"] == "Settings it sets"
    shown = text[text.index(PART_LABELS["settings"]) :]
    for value in ("THEME_zq4", "dark_zq5", "PAGE_SIZE", "50_zq6"):
        assert value in shown


def test_every_part_has_a_label_in_the_parts_order():
    assert tuple(PART_LABELS) == PARTS
    assert all(label.strip() for label in PART_LABELS.values())


def test_the_answer_form_holds_the_fingerprint_the_read_gave(
    change_manager, instance, read_body, session
):
    instance.replies(200, read_body)
    page = Page(got(change_manager, work_path(), session).text)
    [form] = page.answer_forms()
    assert form["action"] == f"{work_path()}/versions/1/answer"
    by_name = {}
    for given in form["inputs"]:
        by_name.setdefault(given["name"], []).append(given)
    assert set(by_name) == {FINGERPRINT, CHOICE, REASON}
    [fingerprint] = by_name[FINGERPRINT]
    assert fingerprint["value"] == the_version(read_body)[wire.FINGERPRINT]
    assert {given["value"] for given in by_name[CHOICE]} == {wire.APPROVE, wire.REFUSE}


def every_refusal_name():
    return [*(why.name for why in CantAnswer), CouldntRead.__name__]


@pytest.mark.parametrize("refusal", [*every_refusal_name(), "MADE_UP_REFUSAL"])
def test_a_version_the_client_may_not_answer_has_no_form_and_says_why_in_fixed_text(
    change_manager, instance, read_body, session, refusal
):
    version = the_version(read_body)
    version[wire.MAY_ANSWER] = False
    version[wire.REFUSAL] = refusal
    instance.replies(200, read_body)
    response = got(change_manager, work_path(), session)
    assert response.status_code == 200
    page = Page(response.text)
    assert page.answer_forms() == []
    assert CANT_ANSWER_TEXT.get(refusal, CANT_ANSWER_OTHERWISE) in page.text
    assert refusal not in page.text


def test_every_cant_answer_and_couldnt_read_has_fixed_text():
    assert set(CANT_ANSWER_TEXT) == set(every_refusal_name())


def test_every_cant_accept_and_couldnt_read_has_fixed_text_or_is_shown_nothing_and_not_both():
    assert set(CANT_ACCEPT_TEXT).isdisjoint(CANT_ACCEPT_NOT_SHOWN)
    every = {*(why.name for why in CantAccept), CouldntRead.__name__}
    assert set(CANT_ACCEPT_TEXT) | CANT_ACCEPT_NOT_SHOWN == every


def test_a_works_page_shows_where_it_stands_and_its_entries_in_the_records_order(
    change_manager, instance, read_body, session
):
    work = read_body[wire.WORKS][0]
    work[wire.PLACE] = {
        wire.STAGE: "decide",
        wire.ROUND: 2,
        wire.FINISHED: False,
        wire.STOPPED: True,
        wire.CANCELLED: False,
        wire.CLOSED: False,
        wire.MERGED_BUT_NOT_DEPLOYED: False,
        wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: [],
        wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP: None,
        wire.MAY_ACCEPT: False,
        wire.REFUSAL: "STOPPED",
        wire.MAY_DO: [],
    }
    work[wire.ENTRIES] = [
        {"kind": "made-up-first", "at": "2026-12-01T00:00:00+00:00"},
        {"kind": "made-up-second", "detail": {"made": ["up"]}},
    ]
    instance.replies(200, read_body)
    text = Page(got(change_manager, work_path(), session).text).text
    assert "decide" in text
    assert "made-up-first" in text
    assert text.index("made-up-first") < text.index("made-up-second")
    assert '"made"' in text


def test_a_work_cancelled_stopped_and_closed_again_shows_closed(
    change_manager, instance, read_body, session
):
    """D-153: the place the instance's reply gives for the record, shown as it is."""
    ending = Ending("cancelled")
    ending.stop()
    ending.close()
    entries = tuple(ending.flow.record.kept)
    shown = ShownWork(
        work=WORK,
        member=MemberName(client="client-1", name="member-1"),
        entries=(),
        place=where_it_stands(ending.flow.work, entries),
        versions=(),
    )
    replied = work_reply(shown, the_client_may)[wire.WORK]
    read_body[wire.WORKS][0][wire.PLACE] = replied[wire.PLACE]
    instance.replies(200, read_body)
    text = Page(got(change_manager, work_path(), session).text).text
    assert IS_CANCELLED in text
    assert IS_CLOSED in text
    assert IS_STOPPED not in text
    assert "stopped false cancelled true closed true" in text


def test_a_name_not_in_the_read_is_a_404_page(change_manager, instance, read_body, session):
    instance.replies(200, read_body)
    response = got(change_manager, work_path("made-up-no-such-work"), session)
    assert response.status_code == 404
    assert_page_headers(response)


@pytest.mark.parametrize(
    "work",
    [
        f'{FACTS_WORK}["client-1", "member-1", "a/b ?#%"]',
        "made-up work with spaces & é",
        "made-up/../work",
        "made-up/versions/1/answer",
    ],
)
def test_any_works_name_goes_from_its_link_to_its_page(
    change_manager, instance, read_body, session, work
):
    read_body[wire.WORKS][0][wire.WORK] = work
    instance.replies(200, read_body)
    [link] = set(Page(got(change_manager, HOME_PATH, session).text).links) - {DIRECTIVES_PATH}
    assert link == link_to(work)
    response = got(change_manager, link, session)
    assert response.status_code == 200
    [form] = Page(response.text).answer_forms()
    assert form["action"] == f"{link}/versions/1/answer"


@pytest.mark.parametrize("work", ["", ".", ".."])
def test_a_name_no_link_can_hold_is_listed_without_one(
    change_manager, instance, read_body, session, work
):
    read_body[wire.WORKS][0][wire.WORK] = work
    instance.replies(200, read_body)
    response = got(change_manager, HOME_PATH, session)
    assert response.status_code == 200
    assert Page(response.text).links == [DIRECTIVES_PATH]
    assert link_to(work) is None


# What a read can't give.


def test_a_work_that_couldnt_be_read_has_a_503_page_that_says_so(
    change_manager, instance, read_body, session
):
    read_body[wire.UNREAD] = [{wire.WORK: "made-up-unread", wire.WHY: Unreadable.ENTRIES.name}]
    instance.replies(200, read_body)
    response = got(change_manager, work_path("made-up-unread"), session)
    assert response.status_code == 503
    page = Page(response.text)
    assert WORK_COULDNT_BE_READ in page.text
    assert UNREAD_TEXT[Unreadable.ENTRIES.name] in page.text
    assert page.answer_forms() == []


@pytest.mark.parametrize("path", [HOME_PATH, work_path()])
@pytest.mark.parametrize(
    ("status", "body"), [(503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), (500, b"not json")]
)
def test_a_read_that_couldnt_check_is_a_503_page_on_both(
    change_manager, instance, session, path, status, body
):
    instance.replies(status, body)
    response = got(change_manager, path, session)
    assert response.status_code == 503
    assert Page(response.text).answer_forms() == []
    assert_page_headers(response)


@pytest.mark.parametrize("path", [HOME_PATH, work_path()])
def test_a_login_the_instance_refuses_ends_the_session_and_clears_its_cookie(
    change_manager, instance, sessions, session, path
):
    refused = {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    instance.replies(400, refused)
    response = got(change_manager, path, session)
    assert response.status_code == 403
    assert sessions.token_of(session) is None
    cleared = [one for one in response.headers.get_list("set-cookie") if SESSION_COOKIE in one]
    assert cleared != []
    assert all("Max-Age=0" in one for one in cleared)
    [link] = Page(response.text).links
    assert urlsplit(link).path == SIGN_IN_PATH
    assert_page_headers(response)


@pytest.mark.parametrize("path", [HOME_PATH, work_path()])
def test_a_read_refused_for_another_reason_is_a_409_page_naming_no_refusal(
    change_manager, instance, sessions, session, path
):
    instance.replies(
        400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.NOT_A_MEMBER.name}
    )
    response = got(change_manager, path, session)
    assert response.status_code == 409
    assert Refusal.NOT_A_MEMBER.name not in response.text
    assert sessions.token_of(session) is not None


# Escaping.


def test_a_value_holding_markup_is_escaped_on_every_page(
    change_manager, instance, read_body, session
):
    work = read_body[wire.WORKS][0]
    work[wire.WORK] = MARKED
    work[wire.TITLE] = f"title {MARKED}"
    work[wire.MEMBER] = {wire.CLIENT: MARKED, wire.NAME: MARKED}
    work[wire.ENTRIES] = [{MARKED: MARKED}]
    read_body[wire.UNREAD] = [{wire.WORK: f"unread {MARKED}", wire.WHY: Unreadable.ENTRIES.name}]
    instance.replies(200, read_body)
    home = got(change_manager, HOME_PATH, session)
    page = got(change_manager, link_to(MARKED), session)
    assert page.status_code == 200
    for response in (home, page):
        assert "<b>" not in response.text
        assert MARKED not in response.text
        assert Page(response.text).text.count(MARKED) >= 1


def test_content_holding_markup_is_escaped(change_manager, instance, read_body, session):
    # The caller checks a version's fingerprint against its content, so the content is given its
    # own.
    version = the_version(read_body)
    version[wire.CONTENT]["restatement"] = MARKED
    version[wire.FINGERPRINT] = (
        wire.FINGERPRINT_PREFIX + fingerprint_of(encoding_of(version[wire.CONTENT])).sha256
    )
    instance.replies(200, read_body)
    response = got(change_manager, work_path(), session)
    assert response.status_code == 200
    assert "<b>" not in response.text
    assert MARKED in Page(response.text).text


def test_a_page_holds_no_script_and_loads_nothing(change_manager, instance, read_body, session):
    instance.replies(200, read_body)
    for path in (HOME_PATH, work_path()):
        text = got(change_manager, path, session).text.lower()
        assert "<script" not in text
        assert "<link" not in text
        assert " style=" not in text


def test_a_value_utf_8_cant_hold_is_shown_replaced_and_its_work_has_no_link(
    change_manager, instance, read_body, session
):
    # JSON can give a lone surrogate, which UTF-8 can't encode, so a page can't hold it as it is.
    read_body[wire.WORKS][0][wire.ENTRIES] = [{"made_up": "made-up-\ud800-value"}]
    other = copy.deepcopy(read_body[wire.WORKS][0])
    other[wire.WORK] = "made-up-\udc00-work"
    other[wire.TITLE] = "Made up \udc00 title"
    read_body[wire.WORKS].append(other)
    instance.replies(200, read_body)
    home = got(change_manager, HOME_PATH, session)
    assert home.status_code == 200
    assert Page(home.text).links == [work_path(), DIRECTIVES_PATH, work_path()]
    assert "Made up ? title" in Page(home.text).text
    page = got(change_manager, work_path(), session)
    assert page.status_code == 200
    assert "made-up-?-value" in Page(page.text).text
    assert link_to("made-up-\udc00-work") is None


def test_the_instances_own_work_is_labelled_as_the_clients_instance(
    change_manager, instance, read_body, session
):
    read_body[wire.WORKS][0][wire.MEMBER][wire.NAME] = None
    instance.replies(200, read_body)
    home = Page(got(change_manager, HOME_PATH, session).text).text
    page = Page(got(change_manager, work_path(), session).text).text
    assert THE_CLIENTS_INSTANCE in home
    assert THE_CLIENTS_INSTANCE in page
    assert "client-1: None" not in page
