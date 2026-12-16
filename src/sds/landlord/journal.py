"""The landlord's own record of each launch it started, one JSON file for each in its state folder,
so a launch's steps and its end outlive a restart: a step is done once, and an ended launch is never
started again (rule 21). It holds no secret: names, statuses, and the replies sent, a run's output
among them, from a launch that holds no secret (D-155). Each file is for the landlord's user alone,
and an ended launch's steps are forgotten.

A record is `{"client", "work", "round", "number", "ended", "steps"}`, its steps each step's number
as text to the status and body of its one answer. A record that can't be read or written raises
`JournalError`, which the asks answer as couldn't check.
"""

import json
import os
import secrets
from pathlib import Path
from typing import Any, Final

from sds.checks.json_object import object_from

CLIENT: Final = "client"
ENDED: Final = "ended"
STEPS: Final = "steps"
STATUS: Final = "status"
BODY: Final = "body"
REASON: Final = "reason"


class JournalError(Exception):
    """A launch's record can't be read or written. The message says which, never its content."""


class Journal:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def __repr__(self) -> str:
        return f"Journal({self._folder})"

    def read(self, launch: str) -> dict[str, Any] | None:
        """The launch's record, or None when the landlord never started it."""
        path = self._folder / f"{launch}.json"
        try:
            text = path.read_text()
        except FileNotFoundError:
            # Not swallowed: no record is a launch the landlord never started, which None says.
            return None
        except (OSError, UnicodeDecodeError) as error:
            raise JournalError(f"a launch's record can't be read: {type(error).__name__}") from None
        record = object_from(text)
        if record is None or not isinstance(record.get(STEPS), dict):
            raise JournalError("a launch's record isn't one JSON object with its steps")
        return record

    def write(self, launch: str, record: dict[str, Any]) -> None:
        """Replaces the launch's record whole, so a reader sees the old one or the new one."""
        path = self._folder / f"{launch}.json"
        written = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            with os.fdopen(os.open(written, flags, 0o600), "w") as file:
                file.write(json.dumps(record))
            os.replace(written, path)
        except OSError as error:
            written.unlink(missing_ok=True)
            raise JournalError(
                f"a launch's record can't be written: {type(error).__name__}"
            ) from None
