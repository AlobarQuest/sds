"""Rule 30, the restore's part: a manifest comes back from outside, so one of another shape is
no manifest, and nothing is restored on it."""

import json

import pytest

from sds.checks.result import Answer
from sds.landlord.backup_settings import MOST_DUMP_BYTES
from sds.landlord.record_manifest import manifest_from, manifest_key

ENTRIES = {"rows": 1, "newest": {"work": "made-up", "number": 1, "at": "2026-12-15T20:00:00+00:00"}}
GOOD = {"size": 5, "sha256": "ab" * 32, "tables": {"record.entries": ENTRIES}}
BAD = [
    b"not json",
    b"[]",
    json.dumps(GOOD | {"more": 1}).encode(),
    *(
        json.dumps(GOOD | changed).encode()
        for changed in (
            {"size": 0},
            {"size": True},
            {"size": MOST_DUMP_BYTES + 1},
            {"sha256": "AB" * 32},
            {"tables": {}},
            {"tables": {"public.other": ENTRIES}},
            {"tables": {"record.entries": {"rows": -1, "newest": None}}},
            {"tables": {"record.entries": {"rows": 1}}},
            {"tables": {"record.entries": {"rows": 1, "newest": {"work": "made-up"}}}},
        )
    ),
]


def test_rule_30_a_manifest_of_its_shape_is_read_back_as_written():
    manifest = manifest_from(json.dumps(GOOD).encode())
    assert manifest is not None
    assert manifest_from(manifest.as_json()) == manifest


@pytest.mark.parametrize("given", BAD)
def test_rule_30_a_manifest_of_another_shape_isnt_one(given):
    assert manifest_from(given) is None


def test_rule_30_nothing_is_restored_on_a_manifest_that_isnt_one(recording):
    key = recording.backed_up()
    recording.objects[manifest_key(key)] = b"{}"
    ran = len(recording.docker.executed)
    result = recording.restore(key, recording.server.make_database())
    assert result.answer is Answer.COULDNT_CHECK
    assert len(recording.docker.executed) == ran
