"""A file read whole: up to 1 MB from GitHub's contents reply, and over that from its git blob, up
to SDS's own cap. A file that was read and can't be used says so."""

import base64
import json

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import ENTRIES_KEY
from sds.modules.github.whole_file import LARGEST_FILE

SHA = "d" * 40
BIG = b'{"name": "example-app"}' + b" " * (2 * 1024 * 1024)


def not_sent(made, size):
    """GitHub's contents reply for a manifest it doesn't send."""
    return made.manifest_contents("", encoding="none", content="", size=size)


def blob(raw, **changed):
    content = base64.encodebytes(raw).decode()
    return {"sha": SHA, "size": len(raw), "encoding": "base64", "content": content} | changed


def on_big(github, made, reply, size=len(BIG)):
    made.on_manifest(github, made.COMMIT, not_sent(made, size))
    github.on(f"{made.REPO}/git/blobs/{SHA}", reply)


def test_a_manifest_over_1_mb_is_read_from_its_blob(reader, github, made):
    on_big(github, made, blob(BIG))
    assert reader.manifest_text(made.COMMIT).value == BIG.decode()


def test_a_lock_file_over_1_mb_gives_its_versions(reader, github, made):
    raw = made.contents(made.lock({"node_modules/a": {"version": "1.0.0", "x": "y" * 1_100_000}}))
    whole = base64.b64decode(raw["content"])
    made.on_lock(github, made.COMMIT, raw | {"encoding": "none", "content": ""})
    github.on(f"{made.REPO}/git/blobs/{SHA}", blob(whole))
    assert reader.locked_versions(made.COMMIT, ["a"]).value == {"a": "1.0.0"}
    assert reader.locked_version(made.COMMIT, "a").value == "1.0.0"


def test_a_file_over_the_cap_cant_be_used_and_its_blob_isnt_read(reader, github, made):
    made.on_manifest(github, made.COMMIT, not_sent(made, LARGEST_FILE + 1))
    answer = reader.manifest_text(made.COMMIT)
    assert (answer.answer, answer.unusable) == (Read.COULDNT_CHECK, True)
    assert "over 4 MiB" in answer.reason
    assert len(github.sent) == 1


@pytest.mark.parametrize(
    "reply",
    [
        blob(BIG, sha="e" * 40),
        blob(BIG, encoding="utf-8"),
        blob(BIG[:-1]),
        blob(BIG, content="not base64!"),
        {},
    ],
    ids=["another blob", "another encoding", "cut short", "not base64", "no blob"],
)
def test_a_blob_that_isnt_the_file_whole_is_couldnt_check_and_not_the_files_fault(
    reader, github, made, reply
):
    on_big(github, made, reply)
    answer = reader.manifest_text(made.COMMIT)
    assert (answer.answer, answer.unusable) == (Read.COULDNT_CHECK, False)


@pytest.mark.parametrize(
    "lock",
    [
        b"made-up-text",
        b'{"lockfileVersion": 1, "dependencies": {}}',
        json.dumps({"lockfileVersion": 3, ENTRIES_KEY: []}).encode(),
        json.dumps({"lockfileVersion": 3, ENTRIES_KEY: {}}).encode(),
        b"\xff",
    ],
    ids=["not JSON", "version 1", "no entries", "not locked", "not UTF-8"],
)
def test_a_lock_file_read_whole_that_cant_be_used_says_so(reader, github, made, lock):
    made.on_lock(github, made.COMMIT, made.contents(lock))
    answer = reader.locked_versions(made.COMMIT, ["a"])
    assert (answer.answer, answer.unusable) == (Read.COULDNT_CHECK, True)
    assert "made-up-text" not in answer.reason


def test_no_lock_file_is_not_there_only_at_a_commit_github_shows(reader, github, made):
    assert reader.locked_versions(made.COMMIT, []).answer is Read.COULDNT_CHECK
    made.on_commit(github, made.COMMIT)
    assert reader.locked_versions(made.COMMIT, []).answer is Read.NOT_THERE


def test_only_couldnt_check_says_a_file_cant_be_used():
    with pytest.raises(ValueError, match="can't be used"):
        GitHubAnswer("a read", Read.NOT_THERE, unusable=True)
