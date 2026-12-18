"""The read of the exposures (`sds.record.read_the_record.the_exposures`): each notice of the
client's, never as a work; a notice of another client, or of a member that isn't the client's, makes
the whole read unread."""

import pytest

from sds.intake.answers import Taken
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.record.read_the_record import read_the_record, the_exposures
from tests.intake.exposure.conftest import PORTFOLIO, THE_CLIENT


def test_a_notice_is_given_as_an_exposure_and_never_as_a_work(record, report):
    work = report(member="member-1").work

    read = the_exposures(record, PORTFOLIO)
    assert isinstance(read, tuple)
    [shown] = read
    assert shown.work == work
    assert read_the_record(record, PORTFOLIO) == ()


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
def test_a_notice_not_the_clients_makes_the_read_unread(record, report, changes):
    """Each notice is one another portfolio let in, as a record shared with it, or one the client's
    members since left, holds."""
    assert report(**changes).taken is Taken.STORED

    read = the_exposures(record, PORTFOLIO)
    assert isinstance(read, Unread)
    assert "member-not-the-clients" not in read.reason


def test_members_that_cant_be_read_make_the_read_unread(record, report):
    report()
    assert isinstance(the_exposures(record, Unread("made-up reason")), Unread)
