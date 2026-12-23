"""The running landlord, built from its settings, checks the release by the settings that are this
check's own: its list's address, its limit, and its heartbeat's file."""

from datetime import UTC, datetime, timedelta

import pytest

from sds.checks.release_list import LANDLORD
from sds.landlord.__main__ import landlord_from
from sds.landlord.release_note import Note, write_note
from sds.landlord.settings import settings_from
from tests.landlord.health.conftest import place_address
from tests.landlord.running_release.conftest import LANDLORDS, RAW, commit_of
from tests.landlord.test_settings import GOOD


@pytest.mark.parametrize(("limit_hours", "signal"), [(1, "/fail"), (3, "")])
def test_the_check_reads_its_own_list_limit_and_heartbeat_file(world, limit_hours, signal):
    place_address(world.folder / "heartbeat", "https://healthchecks.example.test/ping/the-first")
    settings = settings_from(
        GOOD
        | {
            "SDS_LANDLORD_CLIENTS": str(world.folder / "clients.toml"),
            "SDS_LANDLORD_STATE": str(world.folder / "state"),
            "SDS_LANDLORD_HEARTBEAT_FILE": str(world.folder / "heartbeat"),
            "SDS_LANDLORD_RELEASE_HEARTBEAT_FILE": str(world.folder / "release-address"),
            "SDS_LANDLORD_RELEASES_ADDRESS": RAW,
            "SDS_LANDLORD_RELEASE_LIMIT_SECONDS": str(limit_hours * 3600),
        }
    )
    # The landlord has been behind for two hours, by the clock it runs on.
    world.runs(LANDLORDS, 7, LANDLORD)
    since = datetime.now(UTC) - timedelta(hours=2)
    write_note(world.note, Note(1, commit_of(1), {"the landlord": since}))
    world.outside.sent.clear()

    landlord_from(settings, world.outside, world.docker).running_release.check_on_schedule()

    asked = [each.url for each in world.outside.sent]
    assert asked[0] == RAW
    assert [url for url in asked if "/ping/" in url] == [f"{world.address}{signal}"]
