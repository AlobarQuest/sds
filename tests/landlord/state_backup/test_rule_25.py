"""Rule 25, the state copy's part: after a good copy, the landlord's own copies older than 30 days
are deleted, each named in a log line first, and nothing else is. A restore says what it will put
where before it does."""

import pytest

from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import log_lines
from tests.landlord.state_backup.conftest import BUCKET

# The clock is at 2026-12-15T20:00Z.
OLD = "landlord-state/20261115T195959Z.made-up.dump"
OLDS_MANIFEST = "landlord-state/20261115T195959Z.made-up.manifest.json"
KEPT = "landlord-state/20261115T200000Z.made-up.dump"
OTHERS = (
    "landlord-state/20261001T000000Z-by-hand.dump",
    "landlord-state-two/20261001T000000Z.made-up.dump",
    "client-a-record/20261001T000000Z.made-up.dump",
    "by-hand",
)


def _stored(copying):
    copying.objects.update({key: b"made-up" for key in (OLD, OLDS_MANIFEST, KEPT, *OTHERS)})
    copying.storage.buckets["sds-client-a"] = {OLD: b"made-up"}


def _deleted(copying):
    return [(bucket, key) for what, bucket, _, key in copying.storage.calls if what == "delete"]


def test_rule_25_only_the_states_own_old_copies_are_deleted_each_named_first(copying, capsys):
    _stored(copying)
    copying.copies.copy_when_due()
    assert _deleted(copying) == [(BUCKET, OLD), (BUCKET, OLDS_MANIFEST)]
    assert {KEPT, *OTHERS} <= set(copying.objects)
    assert OLD in copying.storage.buckets["sds-client-a"]
    said = [
        (line["event"], line["key"])
        for line in log_lines(capsys.readouterr())
        if line["event"] in ("deleting an old backup", "fake delete")
    ]
    assert said == [
        ("deleting an old backup", OLD),
        ("fake delete", OLD),
        ("deleting an old backup", OLDS_MANIFEST),
        ("fake delete", OLDS_MANIFEST),
    ]


def test_rule_25_nothing_is_deleted_when_the_copy_fails(copying):
    _stored(copying)
    copying.storage.failing.add("put")
    with pytest.raises(VendorFailed):
        copying.copies.copy_when_due()
    assert _deleted(copying) == []


def test_rule_25_a_delete_that_fails_is_logged_and_the_copy_stands(copying, capsys):
    _stored(copying)
    copying.storage.failing.add("delete")
    copying.copies.copy_when_due()
    assert "old backups not deleted" in [x["event"] for x in log_lines(capsys.readouterr())]
    assert copying.copies.look().reason == ""


def test_rule_25_a_restore_says_what_and_where_before_it_puts_anything_there(
    copying, into, capsys, monkeypatch
):
    key = copying.copied()
    capsys.readouterr()
    seen = []
    get_into = copying.storage.get_into

    def watched(*given):
        seen.extend(log_lines(capsys.readouterr()))
        get_into(*given)

    monkeypatch.setattr(copying.storage, "get_into", watched)
    copying.restore(key, into)
    [line] = seen
    assert (line["backup"], line["into"]) == (key, str(into))
    assert line["copied_at"] == "2026-12-15T20:00:00+00:00"
    assert line["files"]["state/created"] == 2
