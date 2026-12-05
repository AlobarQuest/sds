"""The locked version read: the version npm's lock file locks for one direct dependency."""

import base64
import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read
from sds.modules.github.reader import ENTRIES_KEY, LOCK_FILE

NAME = "left-pad"
VERSION = "1.3.0"


def entry(version=VERSION, **more):
    return {"version": version, "resolved": "https://registry.example/x.tgz", **more}


@pytest.mark.parametrize("lock_version", [2, 3])
def test_the_direct_entry_gives_its_version(reader, github, made, lock_version):
    made.on_lock(
        github,
        made.COMMIT,
        made.contents(made.lock({f"node_modules/{NAME}": entry()}, lock_version)),
    )
    answer = reader.locked_version(made.COMMIT, NAME)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == VERSION


def test_a_scoped_name_gives_its_version(reader, github, made):
    made.on_lock(
        github, made.COMMIT, made.contents(made.lock({"node_modules/@types/node": entry("20.1.0")}))
    )
    assert reader.locked_version(made.COMMIT, "@types/node").value == "20.1.0"


def test_the_read_asks_for_the_lock_file_at_the_commit(reader, github, made):
    made.on_lock(github, made.COMMIT, made.contents(made.lock({f"node_modules/{NAME}": entry()})))
    reader.locked_version(made.COMMIT, NAME)
    [sent] = github.sent
    assert sent.path == f"{made.REPO}/contents/{LOCK_FILE}"
    assert sent.query == {"ref": made.COMMIT}


def test_a_nested_copy_at_another_path_is_ignored(reader, github, made):
    nested = {f"node_modules/other/node_modules/{NAME}": entry("0.9.0")}
    made.on_lock(github, made.COMMIT, made.contents(made.lock(nested)))
    answer = reader.locked_version(made.COMMIT, NAME)
    assert answer.answer is Read.NOT_THERE
    assert answer.value is None


def test_the_direct_entry_wins_over_a_nested_copy(reader, github, made):
    both = {
        f"node_modules/other/node_modules/{NAME}": entry("0.9.0"),
        f"node_modules/{NAME}": entry(),
    }
    made.on_lock(github, made.COMMIT, made.contents(made.lock(both)))
    assert reader.locked_version(made.COMMIT, NAME).value == VERSION


def test_a_whole_lock_file_with_no_entry_is_not_there(reader, github, made):
    made.on_lock(github, made.COMMIT, made.contents(made.lock({"node_modules/other": entry()})))
    answer = reader.locked_version(made.COMMIT, NAME)
    assert answer.answer is Read.NOT_THERE
    assert answer.reason == ""


def couldnt_check(reader, github, made, reply):
    made.on_lock(github, made.COMMIT, reply)
    answer = reader.locked_version(made.COMMIT, NAME)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    return answer.reason


def direct(**changed):
    return {f"node_modules/{NAME}": entry(**changed)}


def test_a_missing_file_is_couldnt_check(reader, github, made):
    assert "404" in couldnt_check(reader, github, made, Reply(404, b'{"message": "Not Found"}'))


@pytest.mark.parametrize("lock_version", [1, 4, "3", 3.0, True, None])
def test_another_lock_file_version_is_couldnt_check(reader, github, made, lock_version):
    couldnt_check(reader, github, made, made.contents(made.lock(direct(), lock_version)))


@pytest.mark.parametrize("version", ["", "  ", None, 3, ["1.0.0"], {"v": "1"}])
def test_a_version_that_isnt_non_blank_text_is_couldnt_check(reader, github, made, version):
    couldnt_check(reader, github, made, made.contents(made.lock(direct(version=version))))


def test_an_entry_with_no_version_is_couldnt_check(reader, github, made):
    lock = made.lock({f"node_modules/{NAME}": {"link": True}})
    couldnt_check(reader, github, made, made.contents(lock))


@pytest.mark.parametrize("value", [None, "1.3.0", [], 7])
def test_an_entry_that_isnt_an_object_is_couldnt_check(reader, github, made, value):
    couldnt_check(reader, github, made, made.contents(made.lock({f"node_modules/{NAME}": value})))


@pytest.mark.parametrize("entries", [None, [], "x", 3])
def test_entries_that_arent_an_object_are_couldnt_check(reader, github, made, entries):
    lock = {"lockfileVersion": 3, ENTRIES_KEY: entries}
    couldnt_check(reader, github, made, made.contents(lock))


def test_a_lock_file_with_no_entries_is_couldnt_check(reader, github, made):
    couldnt_check(reader, github, made, made.contents({"lockfileVersion": 3}))


def test_a_lock_file_larger_than_github_serves_whole_is_couldnt_check(reader, github, made):
    # GitHub's object reply for a file of 1 to 100 MB: empty content, encoding "none".
    larger = made.contents(made.lock(direct()), encoding="none", content="", size=2_000_000)
    couldnt_check(reader, github, made, larger)


@pytest.mark.parametrize(
    "changed",
    [
        {"encoding": "utf-8"},
        {"encoding": None},
        {"type": "dir"},
        {"type": "symlink"},
        {"path": "other/" + LOCK_FILE},
        {"size": 3},
        {"size": -1},
        {"size": "10"},
        {"content": "not base64 !"},
        {"content": "\u00e9t\u00e9"},
        {"content": None},
    ],
)
def test_a_reply_that_isnt_the_whole_file_in_base64_is_couldnt_check(reader, github, made, changed):
    couldnt_check(reader, github, made, made.contents(made.lock(direct()), **changed))


def test_a_reply_that_lists_a_directory_is_couldnt_check(reader, github, made):
    couldnt_check(reader, github, made, Reply(200, json.dumps([made.contents(b"{}")]).encode()))


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"",
        b"[1, 2]",
        b"\xff\xfe",
        b'{"lockfileVersion": NaN}',
        b'{"lockfileVersion": 3, "lockfileVersion": 2}',
        b'{"x": ' + b"[" * 100_000 + b"]" * 100_000 + b"}",
    ],
)
def test_a_lock_file_that_isnt_one_json_object_is_couldnt_check(reader, github, made, raw):
    couldnt_check(reader, github, made, made.contents(raw))


def test_a_sender_failure_is_couldnt_check(reader, github, made):
    github.raises = OSError("connection reset")
    assert reader.locked_version(made.COMMIT, NAME).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "name",
    [
        "",
        " left-pad",
        "left pad",
        ".hidden",
        "_private",
        "a/node_modules/b",
        "@scope/a/b",
        "@scope/",
        "@/name",
        "@scope/..",
        "@scope/.",
        "@./name",
        "../x",
        "left-pad\n",
        "a" * 215,
        "na!me",
        None,
        7,
    ],
)
def test_a_name_that_isnt_npms_form_is_refused_before_anything_is_sent(reader, github, made, name):
    with pytest.raises(ValueError) as refused:
        reader.locked_version(made.COMMIT, name)
    assert github.sent == []
    if isinstance(name, str) and name.strip():
        assert name.strip() not in str(refused.value)


@pytest.mark.parametrize(
    "name", ["left-pad", "@types/node", "@scope/.dot", "@scope/_under", "JSONStream", "a" * 214]
)
def test_a_name_in_npms_form_is_read(reader, github, made, name):
    made.on_lock(github, made.COMMIT, made.contents(made.lock({f"node_modules/{name}": entry()})))
    assert reader.locked_version(made.COMMIT, name).value == VERSION


def test_a_commit_of_the_wrong_shape_is_refused_before_anything_is_sent(reader, github):
    with pytest.raises(ValueError):
        reader.locked_version("main", NAME)
    assert github.sent == []


def test_no_reason_holds_the_name_a_version_or_the_files_text(reader, github, made):
    name = "zz-distinctive-dependency-q7"
    marker = "zz-distinctive-text-q7"
    bad = [
        made.lock({f"node_modules/{name}": {"version": " ", "note": marker}}),
        made.lock({f"node_modules/{name}": marker}),
        made.lock({f"node_modules/{name}": entry("9.9.9-zz")}, 1),
        {"lockfileVersion": marker, ENTRIES_KEY: {}},
        {"lockfileVersion": 3, ENTRIES_KEY: marker},
        (marker + " not json").encode(),
    ]
    for lock in bad:
        github.routes.clear()
        made.on_lock(github, made.COMMIT, made.contents(lock))
        answer = reader.locked_version(made.COMMIT, name)
        assert answer.answer is Read.COULDNT_CHECK
        encoded = base64.b64encode(marker.encode()).decode()
        for secret in (name, marker, "9.9.9", LOCK_FILE, encoded):
            assert secret not in answer.reason
