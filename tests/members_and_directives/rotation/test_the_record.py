"""A rotation's work, as the record gives it out: the client's instance's own work, naming the
client and no member. It's never read as a member's work, nor given out as unread."""

from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.entries import SecretToRotate
from sds.orchestrator.stages import Stage
from sds.record.read_the_record import (
    NOT_NAMED,
    ShownInstancesWork,
    Unreadable,
    UnreadWork,
    read_one_work,
)
from tests.record.reading.conftest import a_page


def test_a_rotation_is_given_out_as_the_instances_own_work(exposed):
    client = exposed.world.vault.client
    exposed.run()

    own = read_one_work(exposed.record, Portfolio(client, []), exposed.work)

    assert type(own) is ShownInstancesWork
    assert (own.work, own.client) == (exposed.work, client.name)
    assert type(own.entries[0]) is SecretToRotate
    assert own.place is not None
    assert own.place.stage is Stage.WATCH_AND_REPORT
    assert [version.number for version in own.versions] == [1]


def test_a_rotation_is_listed_as_no_members_work(exposed):
    client = exposed.world.vault.client
    portfolio = Portfolio(client, [Member("member-1", client)])

    page = a_page(exposed.record, members=portfolio)
    assert [(work.work, work.member) for work in page.works] == [(exposed.work, None)]
    assert page.unread == ()


def test_a_rotation_of_another_client_is_a_line_that_names_nothing(exposed):
    another = Portfolio(Client("another client", "a passkey"), [])

    page = a_page(exposed.record, members=another)
    assert page.works == ()
    assert page.unread == (UnreadWork(work=NOT_NAMED, why=Unreadable.NOT_SHOWN, error=None),)

    alone = read_one_work(exposed.record, another, exposed.work)
    assert type(alone) is Unread
    assert "about another client" in alone.reason
    assert exposed.work not in alone.reason
