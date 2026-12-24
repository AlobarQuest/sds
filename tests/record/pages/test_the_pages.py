"""The pages of a client's works: newest first, each work on one page, and no other client's."""

from dataclasses import replace
from datetime import timedelta

from sds.identity_and_secrets.inventory import ROTATED
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.entries import WhyRotate
from sds.record.read_the_record import read_a_page
from sds.record.work_pages import WORKS_ON_A_PAGE
from tests.decide.conftest import requested
from tests.orchestrator.conftest import START, InMemoryRecord
from tests.record.pages.conftest import finished, finished_works, put_in
from tests.record.reading.conftest import (
    EVERYONE,
    PORTFOLIO,
    a_page,
    asked_for,
    requested_by_another,
)
from tests.release.conftest import reading_flow

MANY = WORKS_ON_A_PAGE * 2 + 3


def names(page):
    return [work.work for work in page.works]


def test_the_pages_together_hold_each_work_once_newest_first(pages, fresh):
    finished_works(fresh, MANY)

    read = [a_page(pages, number) for number in (1, 2, 3)]

    assert [name for page in read for name in names(page)] == [
        finished(number) for number in reversed(range(MANY))
    ]
    assert [len(page.works) for page in read] == [WORKS_ON_A_PAGE, WORKS_ON_A_PAGE, 3]
    assert {page.pages for page in read} == {3}
    assert {page.waiting for page in read} == {()}


def test_a_full_last_page_has_none_after_it(pages, fresh):
    finished_works(fresh, WORKS_ON_A_PAGE)

    first, after = (a_page(pages, number) for number in (1, 2))

    assert (len(first.works), first.pages) == (WORKS_ON_A_PAGE, 1)
    assert (after.works, after.waiting, after.pages) == ((), (), 1)


def test_an_empty_record_has_one_page_with_no_work(pages):
    page = a_page(pages, 1)
    assert (page.works, page.waiting, page.unread, page.pages) == ((), (), (), 1)


def test_works_are_ordered_by_their_first_entry_and_not_their_last(pages, make_flow):
    older, newer = make_flow("older"), make_flow("newer", START + timedelta(hours=1))
    older.record.add(requested(older))
    newer.record.add(requested(newer))
    older.now = START + timedelta(hours=2)
    older.run()
    assert names(a_page(pages, 1)) == ["newer", "older"]


def test_the_instances_own_work_is_in_its_place_by_age_among_the_members(pages, fresh, make_flow):
    older, newer = make_flow("older"), make_flow("newer", START + timedelta(hours=2))
    older.record.add(requested(older))
    newer.record.add(requested(newer))
    fact = RotationFact(
        client="client-1",
        secret=ROTATED[0],
        why=WhyRotate.EXPOSED,
        fact="made up",
        by=older.module_actor,
        at=START + timedelta(hours=1),
    )
    own = InMemoryRecord()
    rotation = a_secret_to_rotate(own, fact).work
    put_in(fresh, own.entries(rotation))

    assert names(a_page(pages)) == ["newer", rotation, "older"]


def test_another_clients_work_makes_the_page_that_meets_it_unread(pages, fresh, make_flow):
    requested_by_another(make_flow("another-clients", START - timedelta(days=400)))
    finished_works(fresh, WORKS_ON_A_PAGE)

    first = a_page(pages)
    second = read_a_page(pages, PORTFOLIO, 2, EVERYONE)

    assert "another-clients" not in repr(first)
    assert isinstance(second, Unread)
    assert "1 work about another client" in second.reason
    assert "another-clients" not in second.reason


def test_another_clients_work_that_waits_makes_every_page_unread(pages, fresh):
    flow = reading_flow()
    flow.work, flow.start = "another-clients", START - timedelta(days=400)
    first, *rest = asked_for(flow).record.entries(flow.work)
    put_in(fresh, [replace(first, client="client-2"), *rest])
    finished_works(fresh, WORKS_ON_A_PAGE)

    for number in (1, 2):
        read = read_a_page(pages, PORTFOLIO, number, EVERYONE)
        assert isinstance(read, Unread)
        assert "another-clients" not in read.reason
