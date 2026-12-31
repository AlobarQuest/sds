"""The pages of a client's works: newest first, each work on one page, and no other client's."""

from dataclasses import replace
from datetime import timedelta

from sds.identity_and_secrets.inventory import ROTATED
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.people import Client
from sds.orchestrator.entries import WhyRotate
from sds.record import read_the_record
from sds.record.read_the_record import NOT_NAMED, Unreadable, UnreadWork
from sds.record.work_pages import WORKS_ON_A_PAGE
from tests.decide.conftest import requested
from tests.orchestrator.conftest import START, InMemoryRecord
from tests.record.pages.conftest import finished, finished_works, put_in
from tests.record.reading.conftest import (
    THEIR_WORDS,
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
    rotation = a_secret_to_rotate(own, Client("client-1", "a made-up login"), fact).work
    put_in(fresh, own.entries(rotation))

    assert names(a_page(pages)) == ["newer", rotation, "older"]


HIDDEN = UnreadWork(work=NOT_NAMED, why=Unreadable.NOT_SHOWN, error=None)


def test_another_clients_work_is_one_line_on_its_page_and_the_others_still_show(
    pages, fresh, make_flow
):
    requested_by_another(make_flow("another-clients", START - timedelta(days=400)))
    finished_works(fresh, WORKS_ON_A_PAGE)

    first, second = a_page(pages, 1), a_page(pages, 2)

    assert (len(first.works), first.unread) == (WORKS_ON_A_PAGE, ())
    assert (second.works, second.unread) == ((), (HIDDEN,))
    for its in ("another-clients", "client-2", THEIR_WORDS[:20]):
        assert its not in repr((first, second))


def test_another_clients_work_that_waits_is_one_line_on_every_page(pages, fresh):
    flow = reading_flow()
    flow.work, flow.start = "another-clients", START - timedelta(days=400)
    first, *rest = asked_for(flow).record.entries(flow.work)
    put_in(fresh, [replace(first, client="client-2"), *rest])
    finished_works(fresh, WORKS_ON_A_PAGE)

    for number, works in ((1, WORKS_ON_A_PAGE), (2, 0)):
        page = a_page(pages, number)
        assert (len(page.works), page.waiting, page.unread) == (works, (), (HIDDEN,))
        assert "another-clients" not in repr(page)


def test_a_work_that_raises_as_its_shown_is_unread_and_the_others_still_show(
    pages, make_flow, monkeypatch
):
    for work in ("work-a", "work-b", "work-c"):
        asked_for(make_flow(work))
    listed, shown = read_the_record.waits_for, read_the_record.refusal_to_answer_version

    def cant_be_listed(work, people, limits):
        if work.work == "work-a":
            raise ValueError("zz-made-up")
        return listed(work, people, limits)

    def cant_be_shown(place, entries, version):
        if version.work == "work-b":
            raise LookupError("zz-made-up")
        return shown(place, entries, version)

    monkeypatch.setattr(read_the_record, "waits_for", cant_be_listed)
    monkeypatch.setattr(read_the_record, "refusal_to_answer_version", cant_be_shown)

    page = a_page(pages)
    assert names(page) == ["work-c"]
    assert [work.work for work in page.waiting] == ["work-c"]
    assert page.unread == (
        UnreadWork(work="work-a", why=Unreadable.ENTRIES, error="ValueError"),
        UnreadWork(work="work-b", why=Unreadable.ENTRIES, error="LookupError"),
    )
