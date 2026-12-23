"""Rule 23, the record's part: no entry's content and no credential is in a log line, a manifest, or
a command, whatever the answer."""

from sds.landlord.record_manifest import manifest_key


def test_rule_23_no_content_and_no_credential_is_logged_or_in_the_manifest(recording, capsys):
    key = recording.backed_up()
    empty = recording.server.make_database()
    recording.restore(key, empty)
    recording.restore(key, empty)
    captured = capsys.readouterr()
    told = captured.out + captured.err + recording.objects[manifest_key(key)].decode()
    told += str(recording.docker.executed)
    bodies = [
        body
        for work in ("made-up-work-1",)
        for (body,) in recording.record.rows(work, "body::text")
    ]
    words = {word for body in bodies for word in body.split('"') if len(word) > 20}
    assert words
    assert not [word for word in words if word in told]
    assert recording.storage.secrets_seen
    assert not [secret for secret in recording.storage.secrets_seen if secret in told]
