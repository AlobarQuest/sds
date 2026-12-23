"""A build Docker ran and says failed is refused by name, `build_failed`, in fixed words, and
nothing runs; one that couldn't be started, or was lost, is couldn't check. Neither is journaled, so
the Warden's retry, with the same ask id, builds again. Nothing the build said reaches a log line or
the reply."""

import pytest

from sds.landlord.vendors import BuildFailed, VendorFailed
from tests.landlord.migrate.conftest import ASK_ID, done, migrate_body


def test_a_failed_build_is_refused_by_name_and_nothing_runs(migrating, capfd):
    migrating.docker.build_raises = BuildFailed("made up")
    assert migrating.ask(migrate_body()) == (403, {"refused": "build_failed"})
    assert migrating.docker.created_runs == []
    assert migrating.journal.read_migration("client-a", ASK_ID) is None
    assert '"build_failed"' in capfd.readouterr().out


def test_a_lost_build_is_couldnt_check_and_nothing_runs(migrating):
    migrating.docker.build_raises = VendorFailed("Docker gave no answer: IncompleteRead")
    assert migrating.ask(migrate_body()) == (503, None)
    assert migrating.docker.created_runs == []


@pytest.mark.parametrize("raised", [BuildFailed("made up"), VendorFailed("made up")])
def test_asked_again_after_a_failed_or_lost_build_it_builds_again(migrating, raised):
    migrating.docker.build_raises = raised
    migrating.ask(migrate_body())
    migrating.docker.build_raises = None
    assert migrating.ask(migrate_body()) == (200, done())
    assert len(migrating.docker.builds) == 2 and len(migrating.docker.started_runs) == 1
