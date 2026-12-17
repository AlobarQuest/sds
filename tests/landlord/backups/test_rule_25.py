"""Rule 25, the backup's part: after a good backup, retention deletes only that database's backups
older than the retention setting, and names each in a log line before it deletes it. A key that
isn't one of its backups is never deleted, and a list or a delete that fails doesn't fail the
backup: it's logged, and the next backup tries again."""

from tests.landlord.backups.conftest import RETENTION_DAYS, backup_body
from tests.landlord.conftest import log_lines

BUCKET = "sds-client-a"
OLD = "a-database/20261130T200000Z.old-made-up-backup.dump"
OLDER = "a-database/20261101T000000Z.older-made-up-backup.dump"
KEPT = "a-database/20261202T000000Z.kept-made-up-backup.dump"
NOT_A_BACKUP = "a-database/20261101T000000Z-by-hand.dump"
NEARLY_A_BACKUP = "a-database/20261101T000000Z.by-hand-dump"
OTHER_DATABASE = "a-database-two/20261101T000000Z.other-made-up-backup.dump"


def _stored(backing):
    backing.storage.buckets[BUCKET] = {
        key: b"made-up" for key in (OLD, OLDER, KEPT, NOT_A_BACKUP, NEARLY_A_BACKUP, OTHER_DATABASE)
    }


def test_rule_25_only_the_databases_backups_past_the_retention_are_deleted(backing):
    assert RETENTION_DAYS == 14
    _stored(backing)
    assert backing.ask(backup_body())[0] == 200
    deleted = [key for what, _, _, key in backing.storage.calls if what == "delete"]
    assert sorted(deleted) == sorted([OLD, OLDER])
    assert {KEPT, NOT_A_BACKUP, NEARLY_A_BACKUP, OTHER_DATABASE} <= set(
        backing.storage.buckets[BUCKET]
    )
    assert [what for what, *_ in backing.storage.calls][:2] == ["put", "keys"]


def test_rule_25_each_delete_is_named_in_a_log_line_before_it_is_made(backing, capsys):
    _stored(backing)
    assert backing.ask(backup_body())[0] == 200
    events = [
        (line["event"], line.get("key"))
        for line in log_lines(capsys.readouterr())
        if line["event"] in ("deleting an old backup", "fake delete")
    ]
    assert events == [
        ("deleting an old backup", OLDER),
        ("fake delete", OLDER),
        ("deleting an old backup", OLD),
        ("fake delete", OLD),
    ]


def test_rule_25_a_list_that_fails_is_logged_and_the_backup_stands(backing, capsys):
    _stored(backing)
    backing.storage.failing.add("keys")
    assert backing.ask(backup_body())[0] == 200
    [line] = [x for x in log_lines(capsys.readouterr()) if x["event"] == "old backups not deleted"]
    assert (line["client"], line["resource"]) == ("client-a", "a-database")
    assert OLD in backing.storage.buckets[BUCKET]


def test_rule_25_a_delete_that_fails_is_tried_again_at_the_next_backup(backing):
    _stored(backing)
    backing.storage.failing.add("delete")
    assert backing.ask(backup_body())[0] == 200
    assert OLDER in backing.storage.buckets[BUCKET]
    backing.storage.failing.clear()
    assert backing.ask(backup_body(ask_id="the-next-made-up-backup"))[0] == 200
    assert not {OLD, OLDER} & set(backing.storage.buckets[BUCKET])


def test_rule_25_nothing_is_deleted_when_the_backup_fails(backing):
    _stored(backing)
    backing.storage.failing.add("put")
    assert backing.ask(backup_body())[0] == 503
    assert [what for what, *_ in backing.storage.calls] == ["put"]
