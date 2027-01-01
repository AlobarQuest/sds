"""Rule 29: what the last release reads has nothing new in it after a move to the landlord's build.
The move's own facts are in a record of their own, which the nightly copy of the state holds."""

from sds.checks.result import Answer
from sds.landlord.app_sources import is_a_source
from sds.landlord.created import RECORD_KEYS
from sds.landlord.state_files import BY_CLIENT
from tests.landlord.move_build.conftest import NAME, moving_landlord

# What the last release reads of where an app is built from.
SOURCES_KEYS = {"repository", "branch", "folder", "dockerfile", "image"}


def test_rule_29_the_records_that_the_last_release_reads_keep_their_keys(moving):
    moving.moved()
    assert set(moving.created()) == RECORD_KEYS
    source = moving.record()["source"]
    assert set(source) == SOURCES_KEYS
    assert is_a_source(source)
    before = {"created", "app-sources", "last-good-clients.toml", "build-moves"}
    assert {path.split("/")[0] for path in moving.kept()} == before


def test_rule_29_a_landlord_started_later_goes_on_from_the_records_alone(tmp_path, monkeypatch):
    with moving_landlord(tmp_path, monkeypatch) as moving:
        moving.coolify.failing.add(("POST", "stop"))
        assert moving.move().answer is Answer.COULDNT_CHECK
        moving.coolify.failing.clear()
        kept = moving.kept()
        assert f"build-moves/client-a.{NAME}.json" in kept
        assert moving.move().answer is Answer.PASSED
    assert "build-moves" in BY_CLIENT
