"""A missed backup's alert stays open while no database of the member's is ready, since a night with
nothing backed up doesn't make the missed one good, and while a work that may be the member's backup
can't be read."""

import pytest

from sds.instance.alert_keys import backup_key, not_stored_key
from sds.intake.answers import Taken
from sds.members_and_directives.kinds_of_change import BACKUP
from sds.orchestrator.entries import Happened
from sds.orchestrator.stages import Stage
from tests.instance.run.not_looked_at.conftest import Unread
from tests.members_and_directives.backup.conftest import DATABASES, NAME, BackupFlow

NONE_READY = {"not_ready": DATABASES}
NONE_NAMED = {"names": ()}


@pytest.fixture
def flow():
    return BackupFlow()


def with_databases(flow, *, names=DATABASES, not_ready=()):
    flow.footprints.names, flow.footprints.not_ready = names, not_ready


@pytest.fixture
def missed(flow, looked):
    """The runner over a member with one good backup, and the next night's missed."""
    runs = looked(flow)
    flow.report()
    flow.run()
    runs.look(days=1, hours=2, minutes=1)
    assert runs.statuses(backup_key(runs.instance, NAME)) == ["firing"]
    return runs


@pytest.mark.parametrize("databases", [NONE_READY, NONE_NAMED], ids=["none ready", "none named"])
def test_it_ends_only_once_a_backup_is_good(flow, missed, databases):
    key = backup_key(missed.instance, NAME)
    with_databases(flow, **databases)
    missed.look(hours=1)
    missed.look(days=1)
    assert missed.statuses(key) == ["firing"]

    with_databases(flow)
    # The backup still open from the missed night is itself too old, so the next one makes it good.
    for _ in range(2):
        missed.look(hours=1)
        assert set(missed.statuses(key)) == {"firing"}
        flow.work = flow.works()[-1]
        flow.run()
    missed.look(hours=1)
    assert missed.statuses(key)[-1] == "resolved"


def test_it_ends_with_no_database_ready_once_the_backup_under_way_is_good(flow, missed):
    with_databases(flow, **NONE_READY)
    flow.work = flow.works()[-1]
    flow.run()
    missed.look(hours=1)
    assert missed.statuses(backup_key(missed.instance, NAME)) == ["firing", "resolved"]


def test_a_footprint_read_again_ends_its_couldnt_check_with_no_database_named(flow, looked):
    runs = looked(flow)
    key = not_stored_key(backup_key(runs.instance, NAME), Taken.COULDNT_CHECK)
    flow.footprints.raises = OSError("zz")
    runs.look()
    assert runs.statuses(key) == ["firing"]

    flow.footprints.raises = None
    with_databases(flow, **NONE_NAMED)
    runs.look(hours=1)
    assert runs.statuses(key) == ["firing", "resolved"]


@pytest.fixture
def last_good(flow, missed, monkeypatch):
    """The last good backup's work. The backup started since is the first that can be read when this
    one can't, and it's recent, so then the record shows no missed night."""
    return Unread(flow.record, flow.works()[0], monkeypatch)


def finishes_the_open_backup(flow):
    flow.work = flow.works()[-1]
    flow.run()


WHOSE = pytest.mark.parametrize("anyones", [False, True], ids=["the member's", "anyone's"])


@WHOSE
@pytest.mark.parametrize("while_unread", [NONE_READY, {}], ids=["none ready", "ready"])
def test_it_stays_open_when_the_last_good_backup_couldnt_be_read(
    flow, missed, last_good, anyones, while_unread
):
    key = backup_key(missed.instance, NAME)
    last_good.is_unread, last_good.anyones = True, anyones
    with_databases(flow, **while_unread)
    missed.look(hours=1)
    assert missed.statuses(key) == ["firing"]

    last_good.is_unread = False
    with_databases(flow, **NONE_READY)
    missed.look(hours=1)
    missed.look(hours=1)
    assert missed.statuses(key) == ["firing"]

    finishes_the_open_backup(flow)
    missed.look(hours=1)
    assert missed.statuses(key) == ["firing", "resolved"]


@WHOSE
def test_a_good_backup_ends_it_once_everything_can_be_read(flow, missed, last_good, anyones):
    key = backup_key(missed.instance, NAME)
    finishes_the_open_backup(flow)
    last_good.is_unread, last_good.anyones = True, anyones
    missed.look(hours=1)
    assert missed.statuses(key) == ["firing"]

    last_good.is_unread = False
    missed.look(hours=1)
    assert missed.statuses(key) == ["firing", "resolved"]


def test_another_members_unread_work_doesnt_hold_it(flow, missed, monkeypatch):
    finishes_the_open_backup(flow)
    another = "another member's backup"
    flow.record.add(
        Happened(
            work=another,
            round=1,
            at=flow.now,
            stage=Stage.INTAKE,
            by=flow.module_actor,
            client=NAME.client,
            member="member-b",
            fact="a backup due",
            kind=BACKUP.name,
        )
    )
    Unread(flow.record, another, monkeypatch).is_unread = True
    missed.look(hours=1)
    assert missed.statuses(backup_key(missed.instance, NAME)) == ["firing", "resolved"]
