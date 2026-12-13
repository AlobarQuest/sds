"""The manifest read: npm's manifest at the repository's root at a commit, as its text."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read
from sds.modules.github.reader import CONTENTS, LOCK_FILE, MANIFEST

TEXT = json.dumps({"name": "made-up-app", "dependencies": {"left-pad": "^1.3.0"}})


def test_the_manifest_gives_its_text(reader, github, made):
    made.on_manifest(github, made.COMMIT, made.manifest_contents(TEXT))
    answer = reader.manifest_text(made.COMMIT)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == TEXT


def test_text_that_isnt_ascii_comes_back_whole(reader, github, made):
    text = '{"description": "café ☃"}'
    made.on_manifest(github, made.COMMIT, made.manifest_contents(text))
    assert reader.manifest_text(made.COMMIT).value == text


def test_the_read_asks_for_the_root_manifest_at_the_commit(reader, github, made):
    made.on_manifest(github, made.COMMIT, made.manifest_contents(TEXT))
    reader.manifest_text(made.COMMIT)
    [sent] = github.sent
    assert sent.method == "GET"
    assert sent.body is None
    assert sent.path == f"{made.REPO}/{CONTENTS}/{MANIFEST}"
    assert sent.query == {"ref": made.COMMIT}


def test_the_text_is_never_in_the_question(reader, github, made):
    made.on_manifest(github, made.COMMIT, made.manifest_contents(TEXT))
    answer = reader.manifest_text(made.COMMIT)
    assert TEXT not in answer.asked
    assert answer.reason == ""


def couldnt_check(reader, github, made, reply):
    made.on_manifest(github, made.COMMIT, reply)
    answer = reader.manifest_text(made.COMMIT)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert "made-up-app" not in answer.reason
    return answer.reason


@pytest.mark.parametrize(
    "changed",
    [
        {"type": "dir"},
        {"type": "symlink"},
        {"path": "other/" + MANIFEST},
        {"path": LOCK_FILE},
        {"encoding": "utf-8"},
        {"encoding": "none", "content": ""},
        {"size": 3},
        {"size": "10"},
        {"content": "not base64 !"},
        {"content": None},
    ],
)
def test_a_reply_that_isnt_the_whole_file_in_base64_is_couldnt_check(reader, github, made, changed):
    couldnt_check(reader, github, made, made.manifest_contents(TEXT, **changed))


def test_a_manifest_that_isnt_utf8_is_couldnt_check(reader, github, made):
    reason = couldnt_check(reader, github, made, made.manifest_contents(b"\xff\xfe{}"))
    assert reason == "the manifest isn't UTF-8 text"


def test_a_reply_that_lists_a_directory_is_couldnt_check(reader, github, made):
    listing = Reply(200, json.dumps([made.manifest_contents(TEXT)]).encode())
    couldnt_check(reader, github, made, listing)


def test_github_failing_is_couldnt_check(reader, github, made):
    couldnt_check(reader, github, made, Reply(500, b"{}"))


def test_a_sender_failure_is_couldnt_check(reader, github, made):
    github.raises = OSError("connection reset")
    assert reader.manifest_text(made.COMMIT).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("commit", ["", "a" * 39, "g" * 40, "A" * 40, None])
def test_a_commit_that_isnt_one_is_refused_before_anything_is_sent(reader, github, commit):
    with pytest.raises(ValueError):
        reader.manifest_text(commit)
    assert github.sent == []


NOT_FOUND = Reply(404, b'{"message": "Not Found"}')


def test_a_404_at_a_commit_github_shows_is_not_there(reader, github, made):
    made.on_manifest(github, made.COMMIT, NOT_FOUND)
    made.on_commit(github, made.COMMIT)
    answer = reader.manifest_text(made.COMMIT)
    assert answer.answer is Read.NOT_THERE
    assert answer.value is None
    assert [sent.path for sent in github.sent] == [
        f"{made.REPO}/{CONTENTS}/{MANIFEST}",
        f"{made.REPO}/commits/{made.COMMIT}",
    ]


def test_a_404_with_the_commit_404_too_is_couldnt_check(reader, github, made):
    assert "404" in couldnt_check(reader, github, made, NOT_FOUND)


@pytest.mark.parametrize(
    "commit_reply", [{"sha": "b" * 40}, {"sha": None}, Reply(500, b"{}"), Reply(403, b"{}")]
)
def test_a_404_where_github_doesnt_show_the_commit_is_couldnt_check(
    reader, github, made, commit_reply
):
    github.on(f"{made.REPO}/commits/{made.COMMIT}", commit_reply)
    couldnt_check(reader, github, made, NOT_FOUND)


def test_the_commit_is_read_only_after_a_404(reader, github, made):
    made.on_manifest(github, made.COMMIT, made.manifest_contents(TEXT))
    reader.manifest_text(made.COMMIT)
    assert len(github.sent) == 1
