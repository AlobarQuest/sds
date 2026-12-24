"""An exposure's notice, as `sds.record.read_the_record` gives it: on a page and alone, never as a
work; a notice of another client, or of a member that isn't the client's, is one line that names
nothing."""

import pytest

from sds.intake.answers import Taken
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.record.read_the_record import NOT_NAMED, Unreadable, UnreadWork, read_a_page, read_one_work
from tests.intake.exposure.conftest import PORTFOLIO, THE_CLIENT
from tests.record.reading.conftest import EVERYONE, a_page


def test_a_notice_is_given_as_an_exposure_and_never_as_a_work(record, report):
    work = report(member="member-1").work

    page = a_page(record, members=PORTFOLIO)
    [shown] = page.exposures
    assert shown.work == work
    assert (page.works, page.waiting, page.unread) == ((), (), ())
    assert read_one_work(record, PORTFOLIO, work) == shown


OTHER = Client(name="another-client", identification="a passkey")


@pytest.mark.parametrize(
    "changes",
    [
        {"client": OTHER.name, "members": Portfolio(OTHER, [])},
        {
            "member": "member-not-the-clients",
            "members": Portfolio(
                THE_CLIENT, [Member(name="member-not-the-clients", client=THE_CLIENT)]
            ),
        },
    ],
    ids=["another client", "another member"],
)
def test_a_notice_not_the_clients_is_a_line_that_names_nothing(record, report, changes):
    """Each notice is one another portfolio let in, as a record shared with it, or one the client's
    members since left, holds."""
    assert report(**changes).taken is Taken.STORED

    page = a_page(record, members=PORTFOLIO)
    assert (page.works, page.waiting, page.exposures) == ((), (), ())
    assert page.unread == (UnreadWork(work=NOT_NAMED, why=Unreadable.NOT_SHOWN, error=None),)


def test_members_that_cant_be_read_make_the_read_unread(record, report):
    report()
    assert isinstance(read_a_page(record, Unread("made-up reason"), 1, EVERYONE), Unread)
