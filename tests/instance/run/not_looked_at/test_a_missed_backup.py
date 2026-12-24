"""A missed backup's alert stays open while no database of the member's is ready: a night with
nothing backed up doesn't make the missed one good."""

import pytest

from sds.instance.alert_keys import backup_key, not_stored_key
from sds.intake.answers import Taken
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
