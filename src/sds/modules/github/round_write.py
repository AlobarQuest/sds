"""The round's write from a launch: the GitHub module's one call that writes a round (D-141).

Make asks for a round to be written from its launch; `round_write_call` holds the call's text. The
module asks the secret store module's landlord caller to read the launch's files out (D-130), and so
never holds the landlord credential; then `branch_writer.GitHubBranchWriter.write_round` writes them
as one commit on the round's branch. In order:

- What isn't read, running, gone, refused, or couldn't check, passes through as the call's answer.
- A path the writer doesn't write, a symlink, fails the round as unwritable, naming each path and
  its kind, and nothing is written.
- No files is nothing to write: the module's answer, never a model's (rules 22, 30), and nothing is
  written.
- Otherwise the files are written. Done is written; already there, refused, and couldn't check
  stay.

The answer holds each file's path, its mode, and its git blob id, or that it was removed, and never
a file's content: the content is dropped once the write returns. Asking again is safe (rule 21):
the files are read out again while the launch stands, and a second write of the same tree is
already there.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from types import UnionType
from typing import Final, NoReturn

from sds.identity_and_secrets.landlord_launch_read import (
    ReadAnswer,
    ReadOut,
    Unwritable,
    is_a_writers_path,
)
from sds.identity_and_secrets.landlord_replies import Refusal, is_a_name
from sds.modules.github.branch_answers import BranchAnswer, BranchWrite, Why
from sds.modules.github.branch_writer import (
    FILE_MODES,
    GitHubBranchWriter,
    Removed,
    Written,
    blob_id,
    round_branch,
)
from sds.modules.github.repository import COMMIT, a_branch, a_commit, a_count
from sds.modules.github.write_answers import check_githubs_reason
from sds.orchestrator.work_name import WorkName
from sds.propose.what_it_may_touch import check_text

# The writer refuses a change or a message before anything is sent; its words can name a path.
NOT_WRITTEN: Final = "the round writer refused the round's files or message before sending any"


class RoundWrite(Enum):
    WRITTEN = "written"
    ALREADY_THERE = "already there"
    NOTHING_TO_WRITE = "nothing to write"
    UNWRITABLE = "unwritable"
    RUNNING = "running"
    GONE = "gone"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a round's write has eight answers; compare it with `is`")


HOLDS_FILES: Final = frozenset({RoundWrite.WRITTEN, RoundWrite.ALREADY_THERE})
_PASSED_ON: Final = {ReadOut.RUNNING: RoundWrite.RUNNING, ReadOut.GONE: RoundWrite.GONE}
_HELD: Final = {
    BranchWrite.DONE: RoundWrite.WRITTEN,
    BranchWrite.ALREADY_THERE: RoundWrite.ALREADY_THERE,
}

type ReadOutFiles = Callable[[str], ReadAnswer]


@dataclass(frozen=True)
class RoundAsk:
    """What Make asks: the work, as SDS names it outside the record (`Given.work_name`), its round,
    the landlord's name for the round's launch, the commit the launch was started from, and the
    commit's message. A value of another shape is refused with `ValueError`, in words that don't
    repeat it."""

    work: WorkName
    round: int
    launch: str
    base: str
    message: str

    def __post_init__(self) -> None:
        check_text(self.work, "a work's name")
        a_count(self.round, "a round")
        if not is_a_name(self.launch):
            raise ValueError("a round's write names the landlord's name for its launch")
        a_commit(self.base)
        check_text(self.message, "the commit's message")


@dataclass(frozen=True)
class WrittenBlob:
    """A file written: its path, its mode, and its git blob id. Never its content."""

    path: str
    mode: str
    blob: str

    def __post_init__(self) -> None:
        if not is_a_writers_path(self.path):
            raise ValueError("a file written has a path the round writer takes")
        if type(self.mode) is not str or self.mode not in FILE_MODES:
            raise ValueError("a file written has a regular file's mode")
        if type(self.blob) is not str or COMMIT.fullmatch(self.blob) is None:
            raise ValueError("a blob id is 40 lowercase hex characters")


type Kept = WrittenBlob | Removed


@dataclass(frozen=True)
class RoundWriteAnswer:
    """What one round's write did. Written and already there give the round's commit, its branch,
    and its files, sorted by path; unwritable gives the paths, sorted; refused gives the landlord's
    refusal or the writer's case, and, for GitHub's own, GitHub's message when the writer kept it;
    couldn't check gives a reason. Each gives nothing else, and none holds a file's content."""

    answer: RoundWrite
    commit: str | None = None
    branch: str | None = None
    files: tuple[Kept, ...] | None = None
    unwritable: tuple[Unwritable, ...] | None = None
    why: Refusal | Why | None = None
    githubs_reason: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, RoundWrite) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `RoundWrite`, and its reason is text")
        _check_written(self)
        if (self.unwritable is not None) is not (self.answer is RoundWrite.UNWRITABLE):
            raise ValueError("unwritable names its paths; nothing else does")
        if self.unwritable is not None:
            _check_sorted(self.unwritable, Unwritable)
        _check_refused(self)
        if (self.answer is RoundWrite.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the others give none")

    def __repr__(self) -> str:
        shown = [f"answer={self.answer.name}"]
        for name in ("commit", "branch", "why", "githubs_reason"):
            if getattr(self, name) is not None:
                shown.append(f"{name}={getattr(self, name)!r}")
        for name in ("files", "unwritable"):
            listed = getattr(self, name)
            if listed is not None:
                shown.append(f"{name}={len(listed)} {[each.path for each in listed]}")
        if self.reason:
            shown.append(f"reason={self.reason!r}")
        return f"RoundWriteAnswer({', '.join(shown)})"

    def __bool__(self) -> NoReturn:
        raise TypeError("a round's write has eight answers; compare its `answer` with `is`")


def _check_written(answer: RoundWriteAnswer) -> None:
    holds = answer.answer in HOLDS_FILES
    if any(
        (each is not None) is not holds for each in (answer.commit, answer.branch, answer.files)
    ):
        raise ValueError("written and already there give the commit, branch, and files; no other")
    if answer.commit is not None and COMMIT.fullmatch(answer.commit) is None:
        raise ValueError("a commit is 40 lowercase hex characters")
    if answer.branch is not None:
        a_branch(answer.branch)
    if answer.files is not None:
        _check_sorted(answer.files, WrittenBlob | Removed)


def _check_refused(answer: RoundWriteAnswer) -> None:
    if (answer.why is not None) is not (answer.answer is RoundWrite.REFUSED):
        raise ValueError("refused says why; nothing else does")
    if answer.why is not None and not isinstance(answer.why, Refusal | Why):
        raise ValueError("a refusal is the landlord's or the round writer's")
    if answer.githubs_reason is not None:
        check_githubs_reason(answer.githubs_reason, githubs_own=answer.why is Why.GITHUB)


def _check_sorted(listed: object, kinds: type | UnionType) -> None:
    """`listed` is a tuple of one or more of `kinds`, its paths sorted, each once."""
    if type(listed) is not tuple or not listed:
        raise ValueError("an answer's files and paths are a tuple of one or more")
    if not all(isinstance(each, kinds) for each in listed):
        raise ValueError("an answer lists its own kind of file")
    paths = [each.path for each in listed]
    if paths != sorted(set(paths)):
        raise ValueError("an answer's paths are sorted, each once")


def write_round_from_launch(
    asked: RoundAsk, read_out: ReadOutFiles, writer: GitHubBranchWriter
) -> RoundWriteAnswer:
    """Write the round `asked` names from its launch: the files `read_out` reads out of it, as one
    commit by `writer`."""
    if type(asked) is not RoundAsk:
        raise ValueError("a round's write is asked with a `RoundAsk`")
    read = read_out(asked.launch)
    if read.answer is not ReadOut.READ:
        return _not_read(read)
    if read.unwritable:
        return RoundWriteAnswer(RoundWrite.UNWRITABLE, unwritable=read.unwritable)
    if not read.files:
        return RoundWriteAnswer(RoundWrite.NOTHING_TO_WRITE)
    files = tuple(_kept(change) for change in read.files)
    try:
        written = writer.write_round(asked.work, asked.round, asked.base, asked.message, read.files)
    except ValueError:
        # Not swallowed: files or a message the writer refuses before sending anything is couldn't
        # check, in fixed words, since the error's text can name a path.
        return RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason=NOT_WRITTEN)
    return _from_the_writer(written, round_branch(asked.work, asked.round), files)


def _not_read(read: ReadAnswer) -> RoundWriteAnswer:
    if read.answer is ReadOut.REFUSED:
        return RoundWriteAnswer(RoundWrite.REFUSED, why=read.refusal)
    if read.answer is ReadOut.COULDNT_CHECK:
        return RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason=read.reason)
    return RoundWriteAnswer(_PASSED_ON[read.answer])


def _kept(change: Written | Removed) -> Kept:
    if isinstance(change, Removed):
        return change
    return WrittenBlob(change.path, change.mode, blob_id(change.content))


def _from_the_writer(
    written: BranchAnswer, branch: str, files: tuple[Kept, ...]
) -> RoundWriteAnswer:
    if written.answer in _HELD:
        held = _HELD[written.answer]
        return RoundWriteAnswer(held, commit=written.commit, branch=branch, files=files)
    if written.answer is BranchWrite.REFUSED:
        return RoundWriteAnswer(
            RoundWrite.REFUSED, why=written.why, githubs_reason=written.githubs_reason
        )
    return RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason=written.reason)
