"""Rule 23, the backup's part: the client's R2 credential goes from where it's placed to the bucket
store alone, and the dump to the bucket alone. Neither reaches a log line or a reply, whatever the
answer."""

import pytest

from tests.landlord.backups.conftest import backup_body
from tests.landlord.conftest import log_lines


def _secrets(backing):
    key_id, secret = backing.credentials["client-a"]
    return [key_id, secret, backing.dump.decode()]


@pytest.mark.parametrize("failing", [None, "put", "keys", "delete"])
def test_rule_23_no_credential_and_no_dump_is_in_a_log_line_or_the_reply(backing, capsys, failing):
    backing.storage.buckets["sds-client-a"] = {
        "a-database/20250101T000000Z.old-made-up-backup.dump": b"old"
    }
    if failing is not None:
        backing.storage.failing.add(failing)
    status, reply = backing.ask(backup_body())
    captured = capsys.readouterr()
    log_lines(captured)
    for value in _secrets(backing):
        assert value not in captured.out + captured.err
        assert value.encode() not in reply
    assert status == (503 if failing == "put" else 200)


def test_rule_23_the_credential_reaches_the_bucket_store_and_nothing_else(backing):
    assert backing.ask(backup_body())[0] == 200
    assert set(backing.storage.secrets_seen) == {backing.credentials["client-a"][1]}


def test_rule_23_a_dump_that_fails_puts_none_of_its_output_in_a_log_line(backing, capsys):
    output = b"made-up row of the members data " + backing.dump
    backing.docker.programs["sh"] = lambda root, arguments: (1, output)
    assert backing.ask(backup_body())[0] == 503
    assert backing.dump.decode() not in capsys.readouterr().out


def test_rule_23_what_pg_dump_writes_to_its_errors_never_reaches_a_log_line(backing, capsys):
    errors = b"pg_dump: error: connection failed: password=" + backing.dump + b"\n"
    backing.docker.programs["sh"] = lambda root, arguments: (1, b"", errors)
    assert backing.ask(backup_body())[0] == 503
    captured = capsys.readouterr()
    assert backing.dump.decode() not in captured.out + captured.err
