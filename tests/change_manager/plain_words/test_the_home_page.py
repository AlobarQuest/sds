"""The home page puts what waits for the client first: works, then onboardings and exposed
credentials that wait for them, above the link to their directives and what already has its answer.
Each work goes by its title, never by its name in the record."""

import time

import pytest

from sds.change_manager.page_text import WAITING
from sds.change_manager.sign_in_parts import HOME_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from tests.change_manager.made_up_pages.test_every_page import PlainView

NAME = 'reported fact: ["client-1", "member-1", "npm a 1 to 2"]'
TITLE = "Update a from 1 to 2 on member-1"


def work(waits_for):
    named = {wire.WORK: NAME, wire.TITLE: TITLE, wire.MEMBER: "member-1"}
    return named | {wire.WAITS_FOR: waits_for}


def exposure(name, marked_by):
    given = {wire.WORK: name, wire.SECRET: name, wire.MEMBER: None, wire.TOLD: 1}
    return given | {wire.MARKED_BY: marked_by}


@pytest.fixture
def home(change_manager, instance, sessions, token):
    """The home page's text outside the technical detail, for a page of the read."""

    def got(**parts):
        body = {wire.PAGE: 1, wire.PAGES: 1, wire.WAITING: [], wire.WORKS: [], wire.UNREAD: []}
        instance.replies(200, body | {wire.ONBOARDINGS: [], wire.EXPOSURES: []} | parts)
        session = sessions.begin(token, int(time.time()) + 600)
        cookie = {"Cookie": f"{SESSION_COOKIE}={session}"}
        return PlainView(change_manager.get(HOME_PATH, headers=cookie).text).text

    return got


def test_what_waits_for_the_client_is_above_everything_else(home):
    text = home(
        waiting=[work(wire.THE_CLIENT)],
        works=[work(wire.THE_CLIENT)],
        onboardings=[
            {wire.MEMBER: "answered-one", wire.MAY_ANSWER: False},
            {wire.MEMBER: "waiting-one", wire.MAY_ANSWER: True},
        ],
        exposures=[exposure("marked_key", "someone"), exposure("waiting_key", None)],
    )
    order = [f"{TITLE} . {WAITING}", "waiting-one", "waiting_key", "Directives and version limits"]
    order += ["answered-one", "marked_key", "All your works"]
    where = [text.index(each) for each in order]
    assert where == sorted(where)


def test_a_work_goes_by_its_title_and_never_by_its_name(home):
    text = home(works=[work(None)])
    assert TITLE in text
    assert NAME not in text and "reported fact" not in text
    assert WAITING not in text


def test_a_works_name_that_couldnt_be_read_is_behind_the_control(home):
    text = home(unread=[{wire.WORK: NAME, wire.WHY: "ENTRIES"}])
    assert "Its history couldn't be read." in text
    assert NAME not in text
