"""Change Manager's list, in pages: every page begins with all that waits for the person, then its
own works, newest first, with links to the pages beside it. Which page is asked for is checked
before anything is read. The Warden's list is the same, and says whom each work waits for."""

import json
import time

import pytest

from sds.change_manager.page_text import (
    ALL_WORKS,
    COULDNT_READ,
    NO_SUCH_PAGE,
    NO_WORKS,
    NO_WORKS_ON_THIS_PAGE,
    WAITING_WORKS,
    WARDENS_ALL_WORKS,
    WARDENS_COULDNT_READ,
    WARDENS_WAITING,
)
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH, HOME_PATH, WARDENS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, WARDENS_SESSION_COOKIE
from sds.instance.web import wire
from tests.change_manager.conftest import INSTANCE_URL
from tests.change_manager.test_pages import Page


def a_work(name, waits_for=None):
    return {
        wire.WORK: name,
        wire.TITLE: f"Title of {name}",
        wire.MEMBER: "member-1",
        wire.WAITS_FOR: waits_for,
    }


def a_page(number, pages, works=(), waiting=()):
    return {
        wire.PAGE: number,
        wire.PAGES: pages,
        wire.WAITING: [*waiting],
        wire.WORKS: [*works],
        wire.UNREAD: [],
        wire.ONBOARDINGS: [],
        wire.EXPOSURES: [],
    }


@pytest.fixture
def cookie(sessions, wardens_sessions, token):
    """Both sessions' cookies, each on its own view's pages."""
    ends = int(time.time()) + 600
    client, warden = sessions.begin(token, ends), wardens_sessions.begin(token, ends)
    return {"Cookie": f"{SESSION_COOKIE}={client}; {WARDENS_SESSION_COOKIE}={warden}"}


@pytest.fixture
def got(change_manager, cookie):
    return lambda path: change_manager.get(path, headers=cookie)


VIEWS = pytest.mark.parametrize(
    ("home", "waits", "every", "read"),
    [
        (HOME_PATH, WAITING_WORKS, ALL_WORKS, wire.RECORD),
        (WARDENS_PATH, WARDENS_WAITING, WARDENS_ALL_WORKS, wire.WARDENS_RECORD),
    ],
    ids=["client", "Warden"],
)


@VIEWS
def test_a_page_begins_with_the_old_work_that_waits_then_its_own_in_order(
    got, instance, home, waits, every, read
):
    old = a_work("work-old", wire.THE_CLIENT)
    instance.replies(200, a_page(2, 3, [a_work("work-9"), a_work("work-8")], [old]))

    page = Page(got(f"{home}?page=2").text)

    [(method, url, _headers, _body)] = instance.sent
    assert (method, url) == ("GET", f"{INSTANCE_URL}{read}?page=2")
    said = [waits, "work-old", every, "work-9", "work-8", "Page 2 of 3"]
    where = [page.text.index(each) for each in said]
    assert where == sorted(where)
    assert page.links[-2:] == [f"{home}?page=1", f"{home}?page=3"]


@pytest.mark.parametrize(
    ("number", "beside"), [(1, [2]), (2, [1, 3]), (3, [2])], ids=["first", "middle", "last"]
)
def test_a_page_links_to_the_newer_and_the_older_one_it_has(got, instance, number, beside):
    instance.replies(200, a_page(number, 3))
    page = Page(got(f"{HOME_PATH}?page={number}").text)
    assert page.links == [DIRECTIVES_PATH, *(f"{HOME_PATH}?page={each}" for each in beside)]
    assert NO_WORKS_ON_THIS_PAGE in page.text
    assert NO_WORKS not in page.text


@VIEWS
def test_a_list_of_one_page_links_to_no_other_and_no_waiting_work_shows_no_list_of_it(
    got, instance, home, waits, every, read
):
    instance.replies(200, a_page(1, 1, [a_work("work-9")]))
    page = Page(got(home).text)
    assert not [link for link in page.links if "page=" in link]
    assert every in page.text
    assert waits not in page.text


@pytest.mark.parametrize("home", [HOME_PATH, WARDENS_PATH])
@pytest.mark.parametrize(
    "asked", ["", "0", "-1", "01", "1.5", "one", "%D9%A1", "1&page=2", "9" * 10], ids=repr
)
def test_a_page_that_isnt_a_number_is_a_400_that_reads_nothing(got, instance, home, asked):
    response = got(f"{home}?page={asked}")
    assert response.status_code == 400
    assert NO_SUCH_PAGE in Page(response.text).text
    assert instance.sent == []


@pytest.mark.parametrize("home", [HOME_PATH, WARDENS_PATH])
def test_a_page_past_the_last_is_a_404(got, instance, home):
    instance.replies(200, a_page(4, 3))
    response = got(f"{home}?page=4")
    assert response.status_code == 404
    assert NO_SUCH_PAGE in Page(response.text).text


def test_the_wardens_list_says_whom_each_work_waits_for(got, instance):
    waiting = [a_work("work-1", wire.THE_CLIENT), a_work("work-2", wire.THE_WARDEN)]
    instance.replies(200, a_page(1, 1, [*waiting, a_work("work-3")], waiting))
    text = Page(got(WARDENS_PATH).text).text
    assert text.count("Title of work-1 : member-1. Waiting for the client.") == 2
    assert text.count("Title of work-2 : member-1. Waiting for the Warden.") == 2
    assert text.count("Waiting for") == 4


@pytest.mark.parametrize(
    ("home", "said"),
    [(HOME_PATH, COULDNT_READ), (WARDENS_PATH, WARDENS_COULDNT_READ)],
    ids=["client", "Warden"],
)
def test_an_instance_of_the_release_before_is_couldnt_read_and_never_a_list(
    got, instance, read_body, home, said
):
    """Its reply is every work whole, whatever page it's asked for."""
    instance.replies(200, json.dumps(read_body).encode())
    response = got(home)
    assert response.status_code == 503
    page = Page(response.text)
    assert said in page.text
    assert read_body[wire.WORKS][0][wire.WORK] not in page.text
