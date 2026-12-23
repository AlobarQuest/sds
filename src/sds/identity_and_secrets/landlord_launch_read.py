"""The landlord's contract for reading a launch's changed files out, stated here once. Starting and
removing a launch are stated in `landlord_launch`, running a command in it and closing its network
in `landlord_launch_run`, and what every ask shares, the name and the one refusal, in
`landlord_replies`. Of the landlord's six launch asks, writing files into a launch is stated in
`landlord_launch_write`.

The landlord reads out only from a launch it created for the asking client, and reading changes
nothing in the launch (D-163). The files go from this answer to the GitHub module, which writes
them as one commit; a file's content is never kept in the record, which keeps only each file's
path, mode, and blob id (D-141). So this ask has no module call of its own: the GitHub module's
`round_write` asks for the read, and hands the files to its round writer, in one call.

- Read: one `POST` to `READ_PATH` on the landlord's host, with the body `{"launch": "<name>"}` and
  nothing else. The launch is the landlord's name for it (`RESOURCE_NAME`); a name of another shape
  is refused, `not_a_name`, before anything is sent.
- Changed: every path whose content or mode differs from the commit the launch was started from,
  every path added, and every path removed, compared as git compares a working tree with that
  commit, so an ignored file isn't a changed file. Asking again while nothing runs in the launch
  answers the same files (rule 21).
- `200`: read. Exactly `{"launch", "files"}`: the launch asked (rule 30), and a list of 0 to
  `MOST_FILES` entries, each exactly one of:
  - `{"path", "mode", "content"}`: a file the launch holds. The mode is one of git's modes as
    text. The content is standard base64, padded, of the file's bytes, at most `MOST_FILE_BYTES`
    bytes once decoded; for a symlink, the link's target. A submodule's or a folder's mode
    (`NEVER_IN_A_LAUNCH`) is couldn't check: a launch's tree never holds one.
  - `{"path", "removed": true}`: a path the commit held and the launch doesn't.
  Each path is one the GitHub module's round writer takes; no two entries name the same path; and
  the decoded content of all entries together is at most `MOST_READ_BYTES`.
- `202`: a step is still running in the launch, and the landlord reads out only when none is.
  Exactly the launch asked; the caller asks again later.
- `410`: the launch is gone, removed or past its time limit. Exactly the launch asked.
- `403`: the landlord's one refusal, as for every ask: a launch the landlord didn't create for this
  client.
- Anything else couldn't check, and the landlord's text never reaches a reason.

The answer gives the files as the round writer's own changes, so they're handed on unchanged: a
regular file (`FILE_MODES`) as `Written`, a removed one as `Removed`. The writer writes only
regular files, so a symlink is given only as unwritable, by its path and its mode's name, and its
target isn't kept. So `files` alone is the whole change only when nothing is unwritable; the round's
write fails a round that has any unwritable path, naming each.
"""

import base64
import binascii
from dataclasses import dataclass, fields
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import ENDED_STATUS, LAUNCH_KEY, check_rest
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS, launch_body
from sds.identity_and_secrets.landlord_replies import REFUSED_STATUS, Refusal, is_the_refusal
from sds.identity_and_secrets.outbound import Permit
from sds.modules.github.branch_writer import FILE_MODES, OTHER_MODES, Change, Removed, Written
from sds.modules.github.whole_file import LARGEST_FILE

READ_PATH: Final = "/v1/launch/read"
READ_STATUS: Final = 200
FILES_KEY: Final = "files"
PATH_KEY: Final = "path"
MODE_KEY: Final = "mode"
CONTENT_KEY: Final = "content"
REMOVED_KEY: Final = "removed"
READ_KEYS: Final = frozenset({LAUNCH_KEY, FILES_KEY})
HELD_KEYS: Final = frozenset({PATH_KEY, MODE_KEY, CONTENT_KEY})
REMOVED_KEYS: Final = frozenset({PATH_KEY, REMOVED_KEY})
MOST_FILES: Final = 1_000
# As large as a file the GitHub module reads whole, so a lock file SDS can read can be read out too.
MOST_FILE_BYTES: Final = LARGEST_FILE
MOST_READ_BYTES: Final = 8_388_608
# A submodule's mode and a folder's: a launch's tree never holds either.
NEVER_IN_A_LAUNCH: Final = frozenset({"160000", "040000"})
# The modes a launch may hold that the round writer doesn't write, each by its name: a symlink's.
UNWRITABLE_MODES: Final = {
    mode: name for mode, name in OTHER_MODES.items() if mode not in NEVER_IN_A_LAUNCH
}
# Base64 gives 4 characters for each 3 bytes, padded, so a file's content is never longer.
_LONGEST_CONTENT: Final = -(-MOST_FILE_BYTES // 3) * 4


class ReadOut(Enum):
    READ = "read"
    RUNNING = "running"
    GONE = "gone"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare it with `is`")


@dataclass(frozen=True)
class Unwritable:
    """A path the launch holds in a mode the round writer doesn't write, with that mode's name."""

    path: str
    kind: str

    def __post_init__(self) -> None:
        if not is_a_writers_path(self.path):
            raise ValueError("an unwritable path is one the round writer takes")
        if self.kind not in UNWRITABLE_MODES.values():
            raise ValueError("an unwritable path's kind is a mode's name a launch may hold")


@dataclass(frozen=True)
class ReadAnswer:
    """Read gives the files, sorted by path, and the unwritable paths, sorted by path; running and
    gone give nothing more, since the caller asked; refused gives the refusal; couldn't check gives
    a reason. Each gives nothing else. Its `repr` gives counts and paths, never a file's content."""

    answer: ReadOut
    files: tuple[Change, ...] | None = None
    unwritable: tuple[Unwritable, ...] | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, ReadOut) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `ReadOut`, and its reason is text")
        if self.answer is ReadOut.READ:
            _check_read(self.files, self.unwritable)
        elif (self.files, self.unwritable) != (None, None):
            raise ValueError("only read gives the files and the unwritable paths")
        check_rest(self.answer is ReadOut.REFUSED, self.answer is ReadOut.COULDNT_CHECK, self)

    def __repr__(self) -> str:
        shown = {each.name: getattr(self, each.name) for each in fields(self)}
        if self.files is not None:
            shown[FILES_KEY] = f"{len(self.files)} {[change.path for change in self.files]}"
        return f"ReadAnswer({', '.join(f'{name}={value!r}' for name, value in shown.items())})"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare its `answer` with `is`")


def is_a_writers_path(path: object) -> bool:
    """Whether the round writer takes `path`: the writer's own check, made by building the one
    change that holds only a path."""
    if type(path) is not str:
        return False
    try:
        Removed(path)
    except ValueError:
        # Not swallowed: a path the writer refuses is the contract's mistake, which the caller
        # gives as couldn't check. The error's text names the path, so it isn't kept.
        return False
    return True


def read_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == READ_PATH

    return permit


def read_answer_from(status: int, body: bytes, launch: str) -> ReadAnswer:
    """The answer the landlord's reply gives to the read of `launch`."""
    if status == READ_STATUS:
        return _read(object_from(body), launch)
    if status in (RUNNING_STATUS, ENDED_STATUS):
        if object_from(body) != launch_body(launch):
            return couldnt_read("the landlord's reply isn't exactly the launch asked to read")
        return ReadAnswer(ReadOut.RUNNING if status == RUNNING_STATUS else ReadOut.GONE)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_read("the landlord's 403 reply isn't the contract's one refusal")
        return ReadAnswer(ReadOut.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_read(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_read(reason: str) -> ReadAnswer:
    return ReadAnswer(ReadOut.COULDNT_CHECK, reason=reason)


def _read(parsed: dict[str, object] | None, launch: str) -> ReadAnswer:
    if parsed is None or set(parsed) != READ_KEYS:
        return couldnt_read("the landlord's read reply doesn't have exactly the contract's keys")
    if parsed[LAUNCH_KEY] != launch:
        return couldnt_read("the landlord's read reply is about a launch that wasn't asked")
    entries = parsed[FILES_KEY]
    if type(entries) is not list or len(entries) > MOST_FILES:
        return couldnt_read(f"the landlord's files aren't a list of at most {MOST_FILES} entries")
    read: list[Change | Unwritable] = []
    total = 0
    for entry in entries:
        each = _entry(entry)
        if each is None:
            return couldnt_read("an entry in the landlord's files isn't of the contract's shape")
        change, size = each
        total += size
        # Checked as each entry is decoded, so a read past the bound stops there.
        if total > MOST_READ_BYTES:
            return couldnt_read(f"the landlord's files hold more than {MOST_READ_BYTES} bytes")
        read.append(change)
    if len({each.path for each in read}) != len(read):
        return couldnt_read("the landlord's files name one path twice")
    by_path = sorted(read, key=lambda each: each.path)
    return ReadAnswer(
        ReadOut.READ,
        files=tuple(each for each in by_path if not isinstance(each, Unwritable)),
        unwritable=tuple(each for each in by_path if isinstance(each, Unwritable)),
    )


def _entry(entry: object) -> tuple[Change | Unwritable, int] | None:
    """The change one entry gives, with its content's size, or None when it isn't the contract's."""
    if type(entry) is not dict or not is_a_writers_path(entry.get(PATH_KEY)):
        return None
    path = entry[PATH_KEY]
    if set(entry) == REMOVED_KEYS:
        return (Removed(path), 0) if entry[REMOVED_KEY] is True else None
    mode, content = entry.get(MODE_KEY), _decoded(entry.get(CONTENT_KEY))
    if set(entry) != HELD_KEYS or type(mode) is not str or content is None:
        return None
    if mode in FILE_MODES:
        return Written(path, content, mode), len(content)
    if mode in UNWRITABLE_MODES:
        return Unwritable(path, UNWRITABLE_MODES[mode]), len(content)
    return None


def _decoded(content: object) -> bytes | None:
    """The bytes `content` holds as standard, padded base64, at most `MOST_FILE_BYTES`, or None."""
    if type(content) is not str or len(content) > _LONGEST_CONTENT:
        return None
    try:
        decoded = base64.b64decode(content, validate=True)
    except (binascii.Error, ValueError):
        # Not swallowed: content that isn't base64 is the contract's mistake, which the caller
        # gives as couldn't check. The error's text can repeat the content, so it isn't kept.
        return None
    return decoded if len(decoded) <= MOST_FILE_BYTES else None


def _check_read(files: object, unwritable: object) -> None:
    if type(files) is not tuple or not all(isinstance(each, Written | Removed) for each in files):
        raise ValueError("read gives its files as the round writer's changes")
    if type(unwritable) is not tuple or not all(
        isinstance(each, Unwritable) for each in unwritable
    ):
        raise ValueError("read gives its unwritable paths, each with its mode's name")
    paths = [each.path for each in files]
    others = [each.path for each in unwritable]
    if paths != sorted(paths) or others != sorted(others):
        raise ValueError("read gives its files and its unwritable paths sorted by path")
    if len({*paths, *others}) != len(paths) + len(others):
        raise ValueError("read names each path once")
