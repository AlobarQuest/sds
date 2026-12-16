"""The one action a model's reply asks for in Make's model loop, read strictly (D-169; rule 30).

A reply is exactly one JSON object and nothing else, one of:
- `{"action": "write", "files": [...]}`: each file `{"path", "content", "mode"}`, its whole content
  as text and its mode `100644` or `100755`, or `{"path", "removed": true}`. The files are within
  the landlord's write's caps (`landlord_launch_write.checked_files`).
- `{"action": "run", "command": [...]}`: one command, as a list of arguments. Whether the work
  allows it is the model station's check (`allowed_commands.check`), not this reader's.
- `{"action": "done"}`.

Anything else is malformed, and `action_from` gives None. Nothing here repeats what the model sent:
a write's `repr` gives its paths, and a run's gives nothing of its command.
"""

from dataclasses import dataclass, field
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch_write import checked_files
from sds.modules.github.branch_writer import Change, Removed, Written

ACTION_KEY: Final = "action"
CONTENT_KEY: Final = "content"
MODE_KEY: Final = "mode"
PATH_KEY: Final = "path"
REMOVED_KEY: Final = "removed"
WRITE: Final = "write"
RUN: Final = "run"
DONE: Final = "done"
FILE_KEYS: Final = frozenset({PATH_KEY, CONTENT_KEY, MODE_KEY})
REMOVED_KEYS: Final = frozenset({PATH_KEY, REMOVED_KEY})


@dataclass(frozen=True)
class WriteFiles:
    files: tuple[Change, ...] = field(repr=False)

    def paths(self) -> tuple[str, ...]:
        return tuple(change.path for change in self.files)


@dataclass(frozen=True)
class RunCommand:
    command: tuple[object, ...] = field(repr=False)


@dataclass(frozen=True)
class Done:
    pass


type Action = WriteFiles | RunCommand | Done


def action_from(text: str) -> Action | None:
    """The action `text` asks for, or None when it's malformed."""
    body = object_from(text.strip())
    if body is None:
        return None
    kind = body.get(ACTION_KEY)
    if kind == DONE and set(body) == {ACTION_KEY}:
        return Done()
    if kind == RUN and set(body) == {ACTION_KEY, "command"}:
        command = body["command"]
        return RunCommand(tuple(command)) if type(command) is list else None
    if kind == WRITE and set(body) == {ACTION_KEY, "files"}:
        return _write(body["files"])
    return None


def _write(files: object) -> WriteFiles | None:
    if type(files) is not list:
        return None
    changes = [_change(entry) for entry in files]
    if not all(changes):
        return None
    try:
        return WriteFiles(checked_files(tuple(change for change in changes if change)))
    except ValueError:
        # Not swallowed: files past the write's caps, or naming a path twice, are malformed.
        return None


def _change(entry: object) -> Change | None:
    if type(entry) is not dict:
        return None
    try:
        if set(entry) == REMOVED_KEYS and entry[REMOVED_KEY] is True:
            return Removed(entry[PATH_KEY])
        content = entry.get(CONTENT_KEY)
        if set(entry) == FILE_KEYS and type(content) is str:
            return Written(entry[PATH_KEY], content.encode(), entry[MODE_KEY])
    except (ValueError, UnicodeEncodeError):
        # Not swallowed: a path or mode the round writer refuses, or content that isn't text it
        # can write, is malformed.
        return None
    return None
