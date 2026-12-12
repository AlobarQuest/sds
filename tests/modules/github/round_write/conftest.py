"""A stand-in read-out, a round asked of it, and made-up answers, for the round's write from its
launch. Nothing here is real.

The branch writer and the fake GitHub's round are the branch write's own, from
`tests/modules/github/branch/conftest.py`, reused here, so the write goes through the real writer,
the real outbound guard, and its real permit. The stand-in read-out stands where the store module's
landlord caller's `read_out` stands; a test that needs the landlord's own reply builds its answer
with the contract's `read_answer_from`.
"""

import hashlib
import json
from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.landlord_launch_read import ReadAnswer, ReadOut, Unwritable
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github.branch_answers import Why
from sds.modules.github.branch_writer import Removed, Written, round_branch
from sds.modules.github.round_write import (
    RoundAsk,
    RoundWrite,
    RoundWriteAnswer,
    WrittenBlob,
    write_round_from_launch,
)
from sds.modules.github.round_write_call import reply
from tests.modules.github.branch.conftest import (
    BASE,
    COMMIT,
    HELLO,
    ROUND,
    WORK,
    Round,
    a_round,
    branch_writer,
)

__all__ = ["a_round", "branch_writer"]

LAUNCH = "client-a-round-1"
BRANCH = round_branch(WORK, ROUND)
GITHUBS = "Reference update failed"
# The read-out's files, sorted by path, as the landlord caller gives them: the branch write's own.
FILES = (
    Written("bin/run", b"", "100755"),
    Removed("old/notes.txt"),
    Written("src/hello.txt", HELLO, "100644"),
)


def gits_blob_id(content: bytes) -> str:
    """Git's blob id for `content`, worked out here, apart from the module's own."""
    return hashlib.sha1(b"blob %d\x00" % len(content) + content, usedforsecurity=False).hexdigest()


KEPT = (
    WrittenBlob("bin/run", "100755", gits_blob_id(b"")),
    Removed("old/notes.txt"),
    WrittenBlob("src/hello.txt", "100644", gits_blob_id(HELLO)),
)
ASKED = RoundAsk(WORK, ROUND, LAUNCH, BASE, Round.MESSAGE)

# One of each answer and each answer's case, for the call's text.
ANSWERS = {
    "written": RoundWriteAnswer(RoundWrite.WRITTEN, commit=COMMIT, branch=BRANCH, files=KEPT),
    "already there": RoundWriteAnswer(
        RoundWrite.ALREADY_THERE, commit="6" * 40, branch=BRANCH, files=KEPT[1:]
    ),
    "nothing to write": RoundWriteAnswer(RoundWrite.NOTHING_TO_WRITE),
    "unwritable": RoundWriteAnswer(
        RoundWrite.UNWRITABLE,
        unwritable=(Unwritable("a/link", "a symlink"), Unwritable("b", "a symlink")),
    ),
    "running": RoundWriteAnswer(RoundWrite.RUNNING),
    "gone": RoundWriteAnswer(RoundWrite.GONE),
    **{
        f"refused: {why.name}": RoundWriteAnswer(RoundWrite.REFUSED, why=why)
        for why in (*Refusal, *Why)
    },
    "refused: GITHUB, with GitHub's reason": RoundWriteAnswer(
        RoundWrite.REFUSED, why=Why.GITHUB, githubs_reason=GITHUBS
    ),
    "couldn't check": RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason="no answer"),
}


def read(files=FILES, unwritable=()) -> ReadAnswer:
    """The read-out's answer of read, with these files and unwritable paths."""
    return ReadAnswer(ReadOut.READ, files=tuple(files), unwritable=tuple(unwritable))


@dataclass
class StandInReadOut:
    """Gives `answers` in turn, the last from then on, and keeps each launch it was asked for."""

    answers: list[ReadAnswer]
    asked: list[str] = field(default_factory=list)

    def __call__(self, launch: str) -> ReadAnswer:
        self.asked.append(launch)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def blobs(*contents: bytes) -> list:
    """GitHub's replies to the blobs' creates, in turn, for `contents`."""
    return [
        Round.created({"sha": gits_blob_id(each), "url": "https://api.github.com/made-up"})
        for each in contents
    ]


def github_ready(github, *, ref=None) -> None:
    """GitHub before a write of `FILES` that goes through, its reference answered by `ref`. The
    blobs are created in path order: the empty file's, then hello's."""
    Round.ready(github, ref=ref)
    github.on(Round.BLOBS, *blobs(b"", HELLO))


@pytest.fixture
def write_from(branch_writer):
    """Writes the round `asked` names, from a stand-in read-out that gives `answers` in turn.
    Gives the answer and the stand-in."""

    def write(*answers: ReadAnswer, asked: RoundAsk = ASKED):
        read_out = StandInReadOut(list(answers))
        return write_round_from_launch(asked, read_out, branch_writer), read_out

    return write


def reply_body(name: str = "written", /, **changed):
    """A reply's JSON object for `ANSWERS[name]`, with `changed` keys replaced; None leaves a key
    out."""
    whole = json.loads(reply(ASKED, ANSWERS[name])) | changed
    return {key: value for key, value in whole.items() if value is not None}
