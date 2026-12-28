"""Change Manager stays fast as the history grows: over a record of 5,000 finished works, the list
and a work's page each come within a set time, from a set number of entries. The time has room for a
slow runner, and the entries for each release of PostgreSQL's way to the names."""

import time

import pytest

from sds.change_manager.own_pages import link_to
from sds.change_manager.sign_in_parts import HOME_PATH
from sds.record.work_pages import WORKS_ON_A_PAGE
from tests.change_manager.test_pages import Page
from tests.record.pages.conftest import finished, finished_works
from tests.record.reading.conftest import a_page, asked_for

MANY = 5_000
MOST_SECONDS = 3.0
# To find the names, PostgreSQL may read this many entries of each work, however many each holds.
# PostgreSQL 16 reads 5 and 18 reads 3, or 8 before it has measured the table.
MOST_TO_FIND_A_WORK = 8


@pytest.fixture
def each_holds(fresh):
    """The record filled: how many entries each work holds."""
    return finished_works(fresh, MANY)


def test_the_list_and_a_works_page_stay_fast_over_5000_finished_works(
    client, cookie, record, entries_read, each_holds, make_flow
):
    asked_for(make_flow("old-approval"))

    def measured(read):
        before, began = entries_read(), time.monotonic()
        given = read()
        took = time.monotonic() - began
        return given, took, entries_read() - before

    def got(path):
        response, took, read = measured(lambda: client.get(path, headers=cookie))
        assert response.status_code == 200
        return Page(response.text), took, read

    assert each_holds > MOST_TO_FIND_A_WORK * 2
    most = MANY * MOST_TO_FIND_A_WORK + (WORKS_ON_A_PAGE + 1) * each_holds
    pages = {number: got(f"{HOME_PATH}?page={number}") for number in (1, 50, 101)}
    for number, (page, took, read) in pages.items():
        assert link_to("old-approval") in page.links, number
        assert f"Page {number} of 101" in page.text
        assert took < MOST_SECONDS
        assert read < most
    assert link_to(finished(MANY - 1)) in pages[1][0].links

    # The Warden's list looks for more that waits.
    wardens, took, read = measured(lambda: a_page(record, 1))
    assert (len(wardens.works), [work.work for work in wardens.waiting]) == (
        WORKS_ON_A_PAGE,
        ["old-approval"],
    )
    assert took < MOST_SECONDS
    assert read < most

    page, took, read = got(link_to(finished(42)))
    assert finished(42) in page.text
    assert took < MOST_SECONDS
    assert each_holds <= read <= each_holds * 2
