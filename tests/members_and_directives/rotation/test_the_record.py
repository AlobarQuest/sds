"""A rotation's work, as the record gives it out: the client's instance's own work, naming the
client and no member. It's never read as a member's work, nor given out as unread."""

from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Member, Portfolio
from sds.orchestrator.entries import SecretToRotate
from sds.orchestrator.stages import Stage
from sds.record.read_the_record import ShownInstancesWork, read_the_record, the_instances_own_works


def test_a_rotation_is_given_out_as_the_instances_own_work(exposed):
    client = exposed.world.vault.client
    exposed.run()

    read = the_instances_own_works(exposed.record, client.name)
    assert isinstance(read, tuple)
    [own] = read

    assert type(own) is ShownInstancesWork
    assert (own.work, own.client) == (exposed.work, client.name)
    assert type(own.entries[0]) is SecretToRotate
    assert own.place is not None
    assert own.place.stage is Stage.WATCH_AND_REPORT
    assert [version.number for version in own.versions] == [1]


def test_a_rotation_is_left_out_of_the_members_works(exposed):
    client = exposed.world.vault.client
    portfolio = Portfolio(client, [Member("member-1", client)])

    assert read_the_record(exposed.record, portfolio) == ()


def test_a_rotation_of_another_client_makes_the_read_unread(exposed):
    read = the_instances_own_works(exposed.record, "another client")

    assert type(read) is Unread
    assert "1 work of another client" in read.reason
