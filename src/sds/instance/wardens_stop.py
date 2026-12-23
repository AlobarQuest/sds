"""The Warden's stop as a file (rule 35): one switch for all acting, read at every ask.

Only the exact text `clear`, with or without one trailing newline, lets the instance act. The text
`stop`, the same way, is the Warden's stop. Any other text can't be read as either, so it stops all
acting too, at every stage, and the runner raises it as an alert. A file that's missing or can't be
read raises, which `sds.orchestrator.stop.read_stop` takes as a stop that can't be read, naming the
error's type, so it stops and is raised the same way. Its path is `places.WARDENS_STOP_FILE`.
"""

from pathlib import Path
from typing import Final

from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch

CLEAR: Final = "clear"
STOP: Final = "stop"
_CLEAR_TEXTS: Final = frozenset({CLEAR.encode(), f"{CLEAR}\n".encode()})
_STOP_TEXTS: Final = frozenset({STOP.encode(), f"{STOP}\n".encode()})
# More than either text, so a large file is never read whole.
_READ_AT_MOST: Final = 64


def is_clear(text: bytes) -> bool:
    return text in _CLEAR_TEXTS


class StopFile:
    """Meets `sds.orchestrator.stop.WardensStop`."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def ask(self, stage: Stage) -> Switch:
        with self._path.open("rb") as file:
            text = file.read(_READ_AT_MOST)
        if is_clear(text):
            return Switch.CLEAR
        return Switch.STOPPED if text in _STOP_TEXTS else Switch.UNREADABLE
