"""The landlord's contract for writing files into a launch, stated here once. Starting and removing
a launch are stated in `landlord_launch`, running a command in it and closing its network in
`landlord_launch_run`, reading its changed files out in `landlord_launch_read`, and what every ask
shares, the name and the one refusal, in `landlord_replies`. Of the landlord's six launch asks,
this is the last.

The write puts a model's edits into a launch before the commands its piece of work allows run
there (D-169). A file's content is never kept in the record, so this ask has no module call of its
own: how Make for Change's model loop hands a model's edits to it is that loop's design, and the
loop checks the edits before they're written (rule 30).

- Write: one `POST` to `WRITE_PATH` on the landlord's host, with the body `{"launch", "step",
  "files"}` and nothing else (`WriteAsk`). The launch is the landlord's name for it
  (`RESOURCE_NAME`); a name of another shape is refused, `not_a_name`, before anything is sent. The
  step is a whole number from 1, from the same sequence as the launch's runs: the launch and step
  name one act, a run or a write. The files are 1 to `MOST_FILES` entries, in the read-out's own
  shapes: `{"path", "mode", "content"}`, the mode one of `FILE_MODES` and the content standard
  base64, padded, of at most `MOST_FILE_BYTES` bytes; or `{"path", "removed": true}`. No two
  entries name one path, and the content of all entries together is at most `MOST_READ_BYTES`
  bytes. The caps are the read-out's, since a model's edits are read out again from the same
  launch. The ask takes the round writer's own changes, `Written` and `Removed`, and a `Written`
  never holds a symlink's, a submodule's, or a folder's mode, so the ask never makes a symlink or
  any path but a regular file. Any other value is the caller's mistake and raises `ValueError`
  before anything is sent, in words that never repeat a path or a file's content.
- The landlord writes only into a launch it created for the asking client. It writes all of an
  ask's files or none: each written file a regular file in the mode asked, `100644` as `0644`
  (read and write for its owner, read for the rest) and `100755` as `0755` (the same, and run by
  all), owned by the launch's user, whatever mode the path had before; and a removed path that
  isn't there already removed. It refuses a path outside the member's copy, a path through a
  symlink, or a path that's there as anything but a regular file, such as a folder or a symlink.
  Writing runs no code, so the launch's network may be open or closed. It does each step once:
  asking again for the same launch and step answers that one act and never does it again, so a
  later write can't be undone by an earlier one asked again (rule 21).
- `200`: written. Exactly `{"launch", "step", "files"}`: the launch and step asked, and one entry
  for each file asked, in the ask's order, each exactly `{"path", "blob"}` for a file written, the
  blob the git blob id of the content written (`blob_id`), or `{"path", "removed": true}` for a
  path removed. Each path, kind, and blob is the one asked, so the landlord never echoes content;
  a reply that differs is couldn't check, since the landlord did something else under that step
  (rule 30). The reply names no mode, since a blob id covers only the content: a file written is in
  the mode asked by the contract, and a read-out of the launch gives its mode again.
- `202`: a step is still running in the launch, and the landlord writes only when none is; this
  step wasn't done. Exactly the launch and step asked; the caller asks again later.
- `409`: path refused. The landlord refused a path, as above, and wrote nothing. Exactly the launch
  and step asked and the path, one of the ask's.
- `410`: the launch is gone, removed or past its time limit. Exactly the launch asked.
- `403`: the landlord's one refusal, as for every ask: a launch the landlord didn't create for this
  client.
- Anything else couldn't check, and the landlord's text never reaches a reason.
"""

import base64
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    LAUNCH_KEY,
    check_rest,
    check_whole,
)
from sds.identity_and_secrets.landlord_launch_read import (
    CONTENT_KEY,
    FILES_KEY,
    MODE_KEY,
    MOST_FILE_BYTES,
    MOST_FILES,
    MOST_READ_BYTES,
    PATH_KEY,
    REMOVED_KEY,
    is_a_writers_path,
)
from sds.identity_and_secrets.landlord_launch_run import (
    RUN_NAME_KEYS,
    RUNNING_STATUS,
    STEP_KEY,
    is_the_run,
    launch_body,
    the_same,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_STATUS, Refusal, is_the_refusal
from sds.identity_and_secrets.outbound import Permit
from sds.modules.github.branch_writer import Change, Removed, Written, blob_id

WRITE_PATH: Final = "/v1/launch/write"
WRITTEN_STATUS: Final = 200
PATH_REFUSED_STATUS: Final = 409
BLOB_KEY: Final = "blob"
WRITE_KEYS: Final = frozenset({*RUN_NAME_KEYS, FILES_KEY})
PATH_REFUSED_KEYS: Final = frozenset({*RUN_NAME_KEYS, PATH_KEY})


class Write(Enum):
    WRITTEN = "written"
    RUNNING = "running"
    PATH_REFUSED = "path refused"
    GONE = "gone"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare it with `is`")


@dataclass(frozen=True)
class WriteAsk:
    """What one write names. Every value but the launch's name is checked here and raises
    `ValueError`; a launch's name of another shape is refused by whoever sends the ask. Files given
    as a list are kept as a tuple. Its `repr` gives paths, never a file's content."""

    launch: str
    step: int
    files: tuple[Change, ...]

    def __post_init__(self) -> None:
        check_whole(self.step, "a write's step")
        object.__setattr__(self, "files", checked_files(self.files))

    def __repr__(self) -> str:
        paths = [change.path for change in self.files]
        return f"WriteAsk(launch={self.launch!r}, step={self.step!r}, files={paths!r})"

    def body(self) -> dict[str, object]:
        """The ask's body: the launch, the step, and each file's entry, in the ask's order."""
        return {
            LAUNCH_KEY: self.launch,
            STEP_KEY: self.step,
            FILES_KEY: [_asked_entry(change) for change in self.files],
        }


@dataclass(frozen=True)
class WriteAnswer:
    """Written, running, and gone give nothing more, since the caller asked; path refused gives the
    path; refused gives the refusal; couldn't check gives a reason. Each gives nothing else, and
    none gives a file's content."""

    answer: Write
    path: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Write) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Write`, and its reason is text")
        if self.answer is Write.PATH_REFUSED:
            if not is_a_writers_path(self.path):
                raise ValueError("path refused gives a path the round writer takes")
        elif self.path is not None:
            raise ValueError("only path refused gives a path")
        check_rest(self.answer is Write.REFUSED, self.answer is Write.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare its `answer` with `is`")


def checked_files(files: object) -> tuple[Change, ...]:
    """`files` as a tuple, when it's a list or tuple of changes the contract allows; otherwise
    raises `ValueError`, in words that never repeat a path or a file's content."""
    if not isinstance(files, list | tuple) or not 1 <= len(files) <= MOST_FILES:
        raise ValueError(f"a write's files are a list of 1 to {MOST_FILES} changes")
    if not all(isinstance(change, Written | Removed) for change in files):
        raise ValueError("each of a write's files is the round writer's change")
    if len({change.path for change in files}) != len(files):
        raise ValueError("a write names each path once")
    sizes = [len(change.content) for change in files if isinstance(change, Written)]
    if any(size > MOST_FILE_BYTES for size in sizes):
        raise ValueError(f"each file a write gives is at most {MOST_FILE_BYTES} bytes")
    if sum(sizes) > MOST_READ_BYTES:
        raise ValueError(f"the files a write gives are at most {MOST_READ_BYTES} bytes together")
    return tuple(files)


def write_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == WRITE_PATH

    return permit


def write_answer_from(status: int, body: bytes, asked: WriteAsk) -> WriteAnswer:
    """The answer the landlord's reply gives to the write `asked`."""
    parsed = object_from(body)
    if status == WRITTEN_STATUS:
        return _written(parsed, asked)
    if status == RUNNING_STATUS:
        if parsed is None or set(parsed) != set(RUN_NAME_KEYS) or not is_the_run(parsed, asked):
            return couldnt_write("the landlord's running reply isn't exactly the step asked")
        return WriteAnswer(Write.RUNNING)
    if status == PATH_REFUSED_STATUS:
        return _path_refused(parsed, asked)
    if status == ENDED_STATUS:
        if parsed != launch_body(asked.launch):
            return couldnt_write("the landlord's gone reply isn't exactly the launch asked")
        return WriteAnswer(Write.GONE)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_write("the landlord's 403 reply isn't the contract's one refusal")
        return WriteAnswer(Write.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_write(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_write(reason: str) -> WriteAnswer:
    return WriteAnswer(Write.COULDNT_CHECK, reason=reason)


def _asked_entry(change: Change) -> dict[str, object]:
    if isinstance(change, Removed):
        return {PATH_KEY: change.path, REMOVED_KEY: True}
    content = base64.b64encode(change.content).decode()
    return {PATH_KEY: change.path, MODE_KEY: change.mode, CONTENT_KEY: content}


def _written_entry(change: Change) -> dict[str, object]:
    """The landlord's entry for `change` once it's done: the blob written, or removed."""
    if isinstance(change, Removed):
        return {PATH_KEY: change.path, REMOVED_KEY: True}
    return {PATH_KEY: change.path, BLOB_KEY: blob_id(change.content)}


def _written(parsed: dict[str, object] | None, asked: WriteAsk) -> WriteAnswer:
    if parsed is None or set(parsed) != WRITE_KEYS:
        return couldnt_write(
            "the landlord's written reply doesn't have exactly the contract's keys"
        )
    if not is_the_run(parsed, asked):
        return couldnt_write("the landlord's written reply is about a step that wasn't asked")
    entries = parsed[FILES_KEY]
    if type(entries) is not list or len(entries) != len(asked.files):
        return couldnt_write("the landlord's files aren't one entry for each file asked")
    for entry, change in zip(entries, asked.files, strict=True):
        expected = _written_entry(change)
        if type(entry) is not dict or set(entry) != set(expected):
            return couldnt_write("an entry in the landlord's files isn't of the contract's shape")
        if not the_same(entry, expected):
            return couldnt_write(
                "the landlord's files differ from the ask in a path, a kind, a blob, or the order"
            )
    return WriteAnswer(Write.WRITTEN)


def _path_refused(parsed: dict[str, object] | None, asked: WriteAsk) -> WriteAnswer:
    if parsed is None or set(parsed) != PATH_REFUSED_KEYS or not is_the_run(parsed, asked):
        return couldnt_write("the landlord's path refused reply isn't exactly the step asked")
    path = parsed[PATH_KEY]
    if type(path) is not str or path not in {change.path for change in asked.files}:
        return couldnt_write("the landlord refused a path that wasn't asked")
    return WriteAnswer(Write.PATH_REFUSED, path=path)
