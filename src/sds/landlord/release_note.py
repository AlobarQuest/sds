"""What the landlord keeps of its check of the running release (`running_release`), in one file of
its state folder, so that a restart starts no count again:

`{"number", "commit", "behind", "counted_at", "to_say"}`: the newest approved release as last read,
by how many the list held and its commit; each part that doesn't run it, with when that was first
found; when the waiting merges were last counted, null before the first time; and what that count
still has to say in a heartbeat, empty once it's said. It holds no secret.

A note that can't be read, written, or isn't of this shape raises `JournalError`, as the landlord's
other records do: passing over one would start a count again and say nothing.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.landlord_replies import zoned_time
from sds.landlord.journal import JournalError
from sds.landlord.replace_file import replace_file

# Its name in the landlord's state folder.
RELEASE_NOTE: Final = "running-release.json"
KEYS: Final = frozenset({"number", "commit", "behind", "counted_at", "to_say"})
WHAT: Final = "the running release's note"


@dataclass(frozen=True)
class Note:
    """`number` is 0, and `commit` empty, before any release was read."""

    number: int = 0
    commit: str = ""
    behind: Mapping[str, datetime] = field(default_factory=dict)
    counted_at: datetime | None = None
    to_say: str = ""


def read_note(path: Path) -> Note:
    try:
        given = object_from(path.read_bytes())
    except FileNotFoundError:
        # Not swallowed: no file is a landlord that hasn't checked yet, which an empty note says.
        return Note()
    except OSError as error:
        raise JournalError(f"{WHAT} can't be read: {type(error).__name__}") from None
    note = None if given is None or set(given) != KEYS else _note(given)
    if note is None:
        raise JournalError(f"{WHAT} isn't of its shape")
    return note


def write_note(path: Path, note: Note) -> None:
    given = {
        "number": note.number,
        "commit": note.commit,
        "behind": {part: since.isoformat() for part, since in note.behind.items()},
        "counted_at": None if note.counted_at is None else note.counted_at.isoformat(),
        "to_say": note.to_say,
    }
    try:
        replace_file(path, json.dumps(given).encode())
    except OSError as error:
        raise JournalError(f"{WHAT} can't be written: {type(error).__name__}") from None


def _note(given: Mapping[str, object]) -> Note | None:
    number, commit, behind = given["number"], given["commit"], given["behind"]
    counted_at, to_say = zoned_time(given["counted_at"]), given["to_say"]
    if type(number) is not int or number < 1 or not isinstance(behind, dict):
        return None
    if not isinstance(commit, str) or COMMIT.fullmatch(commit) is None:
        return None
    if not isinstance(to_say, str) or (counted_at is None and given["counted_at"] is not None):
        return None
    since = {str(part): at for part, given_at in behind.items() if (at := zoned_time(given_at))}
    return Note(number, commit, since, counted_at, to_say) if len(since) == len(behind) else None
