"""The round's write from a launch: the files read out, then written as the round's one commit.

The answer holds each file's path, mode, and git blob id, or that it was removed, and never its
content. What the read-out gives that isn't read passes through; an unwritable path, and no files,
write nothing.
"""

import base64
import json

import pytest

from sds.identity_and_secrets.landlord_launch_read import (
    READ_STATUS,
    ReadAnswer,
    ReadOut,
    Unwritable,
    couldnt_read,
    read_answer_from,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_answers import Why
from sds.modules.github.branch_writer import Written, blob_id
from sds.modules.github.round_write import (
    NOT_WRITTEN,
    RoundAsk,
    RoundWrite,
    RoundWriteAnswer,
    write_round_from_launch,
)
from tests.modules.github.branch.conftest import (
    BASE,
    COMMIT,
    HELLO,
    OTHER_TREE,
    THEIRS,
    TREE,
    Round,
)
from tests.modules.github.round_write.conftest import (
    ASKED,
    BRANCH,
    GITHUBS,
    KEPT,
    LAUNCH,
    github_ready,
    gits_blob_id,
    read,
)

TARGET = "../made-up-link-target"


def test_the_files_are_written_as_the_rounds_commit_with_gits_blob_ids(write_from, github):
    github_ready(github)
    answer, read_out = write_from(read())
    assert answer == RoundWriteAnswer(RoundWrite.WRITTEN, commit=COMMIT, branch=BRANCH, files=KEPT)
    assert read_out.asked == [LAUNCH]
    entries = Round.body(github, Round.TREES)[0]["tree"]
    assert [(each["path"], each["mode"], each["sha"]) for each in entries] == [
        ("bin/run", "100755", gits_blob_id(b"")),
        ("old/notes.txt", "100644", None),
        ("src/hello.txt", "100644", gits_blob_id(HELLO)),
    ]


@pytest.mark.parametrize("content", [b"", HELLO, bytes(range(256)) * 3])
def test_blob_id_is_gits(content):
    assert blob_id(content) == gits_blob_id(content)


def test_a_branch_that_holds_the_rounds_tree_is_already_there(write_from, github):
    github_ready(github, ref=Round.refused(422))
    Round.on_head(github, THEIRS, TREE, BASE)
    answer, _ = write_from(read())
    assert answer == RoundWriteAnswer(
        RoundWrite.ALREADY_THERE, commit=THEIRS, branch=BRANCH, files=KEPT
    )


def test_no_files_is_nothing_to_write_and_nothing_is_sent(write_from, github):
    answer, _ = write_from(read(files=()))
    assert answer == RoundWriteAnswer(RoundWrite.NOTHING_TO_WRITE)
    assert github.sent == []


def _symlink_read() -> ReadAnswer:
    """The landlord's read of a symlink beside two other files, by the contract's own reading."""
    held = base64.b64encode(HELLO).decode()
    files = [
        {"path": "src/hello.txt", "mode": "100644", "content": held},
        {"path": "a/link", "mode": "120000", "content": base64.b64encode(TARGET.encode()).decode()},
        {"path": "old/notes.txt", "removed": True},
    ]
    body = json.dumps({"launch": LAUNCH, "files": files}).encode()
    return read_answer_from(READ_STATUS, body, LAUNCH)


def test_a_symlink_fails_the_round_naming_it_and_nothing_is_written(write_from, github):
    answer, _ = write_from(_symlink_read())
    assert answer == RoundWriteAnswer(
        RoundWrite.UNWRITABLE, unwritable=(Unwritable("a/link", "a symlink"),)
    )
    assert github.sent == []
    assert TARGET not in repr(answer)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (ReadAnswer(ReadOut.RUNNING), RoundWriteAnswer(RoundWrite.RUNNING)),
        (ReadAnswer(ReadOut.GONE), RoundWriteAnswer(RoundWrite.GONE)),
        *[
            (
                ReadAnswer(ReadOut.REFUSED, refusal=refusal),
                RoundWriteAnswer(RoundWrite.REFUSED, why=refusal),
            )
            for refusal in Refusal
        ],
        (
            couldnt_read("the landlord answered 500"),
            RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason="the landlord answered 500"),
        ),
    ],
)
def test_what_isnt_read_passes_through_and_nothing_is_written(write_from, github, given, expected):
    answer, _ = write_from(given)
    assert answer == expected
    assert github.sent == []


def test_a_taken_branch_is_refused_as_taken(write_from, github):
    github_ready(github, ref=Round.refused(422))
    Round.on_head(github, THEIRS, OTHER_TREE, BASE)
    answer, _ = write_from(read())
    assert answer == RoundWriteAnswer(RoundWrite.REFUSED, why=Why.TAKEN)


def test_githubs_own_refusal_keeps_githubs_message(write_from, github):
    github_ready(github, ref=Round.refused(422, GITHUBS))
    answer, _ = write_from(read())
    assert answer == RoundWriteAnswer(RoundWrite.REFUSED, why=Why.GITHUB, githubs_reason=GITHUBS)


def test_githubs_own_refusal_with_no_message_holds_none(write_from, github):
    github_ready(github, ref=Reply(422, b"{}"))
    answer, _ = write_from(read())
    assert answer == RoundWriteAnswer(RoundWrite.REFUSED, why=Why.GITHUB)


def test_the_writers_couldnt_check_stays(write_from, github):
    answer, _ = write_from(read())
    assert answer.answer is RoundWrite.COULDNT_CHECK
    assert answer.reason.strip()


@pytest.mark.parametrize("where", ["content", "message"])
def test_a_value_error_from_the_writer_is_couldnt_check_in_fixed_words(
    write_from, github, made, where
):
    held = f"Round 1, {made.TOKEN}"
    if where == "content":
        answer, _ = write_from(read(files=(Written("a.txt", held.encode(), "100644"),)))
    else:
        asked = RoundAsk(ASKED.work, ASKED.round, LAUNCH, BASE, held)
        answer, _ = write_from(read(), asked=asked)
    assert answer == RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason=NOT_WRITTEN)
    assert github.sent == []
    assert made.TOKEN not in repr(answer)


def test_an_answer_reads_as_neither_true_nor_false():
    with pytest.raises(TypeError):
        bool(RoundWriteAnswer(RoundWrite.GONE))
    with pytest.raises(TypeError):
        bool(RoundWrite.GONE)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": RoundWrite.WRITTEN},
        {"answer": RoundWrite.WRITTEN, "commit": COMMIT, "branch": BRANCH, "files": ()},
        {"answer": RoundWrite.WRITTEN, "commit": COMMIT, "branch": BRANCH, "files": KEPT[::-1]},
        {"answer": RoundWrite.WRITTEN, "commit": COMMIT, "branch": BRANCH, "files": KEPT * 2},
        {"answer": RoundWrite.WRITTEN, "commit": "A" * 40, "branch": BRANCH, "files": KEPT},
        {"answer": RoundWrite.GONE, "commit": COMMIT},
        {"answer": RoundWrite.UNWRITABLE, "unwritable": ()},
        {"answer": RoundWrite.GONE, "unwritable": (Unwritable("a", "a symlink"),)},
        {"answer": RoundWrite.REFUSED},
        {"answer": RoundWrite.GONE, "why": Why.TAKEN},
        {"answer": RoundWrite.REFUSED, "why": "taken"},
        {"answer": RoundWrite.REFUSED, "why": Why.TAKEN, "githubs_reason": GITHUBS},
        {"answer": RoundWrite.REFUSED, "why": Refusal.NOT_A_NAME, "githubs_reason": GITHUBS},
        {"answer": RoundWrite.COULDNT_CHECK},
        {"answer": RoundWrite.GONE, "reason": "why"},
        {"answer": "gone"},
    ],
)
def test_an_answer_carries_only_its_own_fields(fields):
    with pytest.raises(ValueError):
        RoundWriteAnswer(**fields)


@pytest.mark.parametrize("given", [vars(ASKED), None])
def test_only_a_round_ask_is_written(branch_writer, github, given):
    with pytest.raises(ValueError):
        write_round_from_launch(given, lambda launch: read(), branch_writer)
    assert github.sent == []
