"""One client's Warden's stop on the server (rule 35). A container Coolify replaces loses the file
the instance reads, so the switch has one home here: `wardens-stop` in the client's folder, for root
alone. It holds `clear` or `stop`, as the instance's own file does, and anything else, or no file,
is a stop.

`settle` makes the two the same, by the stricter: a stop in either is a stop in both, and a new
container gets what's kept here. So it never clears anything that says stop. Only `clear` does,
which a person runs.

`stop`, `clear`, and `settle` take turns, so none writes over what another just wrote. A stop writes
here before it waits for its turn, and goes on without one after `STOPS_WAIT`: nothing holds it
up."""

import contextlib
import os
import stat
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from kit_lock import Busy, held
from kit_run import StopRun, couldnt_check
from kit_server import Server

from sds.instance.places import WARDENS_STOP_FILE
from sds.instance.wardens_stop import CLEAR, STOP, is_clear
from sds.landlord.replace_file import replace_file

TURN: Final = "wardens-stop.lock"
STOPS_WAIT: Final = 5.0
OTHERS_WAIT: Final = 30.0


@dataclass(frozen=True)
class StopSwitch:
    """The switch of the client whose instance is `container`, kept in `folder` on the server."""

    server: Server
    container: str
    folder: Path

    @property
    def kept(self) -> Path:
        return self.folder / WARDENS_STOP_FILE.name

    def is_clear_here(self) -> bool:
        """Whether the server's file says clear. One that's missing, that can't be read, or that
        anyone but root could have written says stop."""
        try:
            with os.fdopen(os.open(self.kept, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
                found = os.fstat(file.fileno())
                ours = stat.S_ISREG(found.st_mode) and found.st_uid == os.geteuid()
                shared = found.st_mode & (stat.S_IRWXG | stat.S_IRWXO)
                return ours and not shared and is_clear(file.read(len(CLEAR) + 2))
        except OSError:
            # Not swallowed: what can't be read is a stop, which `settle` writes and says.
            return False

    def settle(self) -> bool:
        """Makes both say the stricter of the two; whether it wrote either. Docker failing raises,
        with neither changed: the instance goes by its own file."""
        with self._turn():
            theirs = self._in_the_container()
            clear = self.is_clear_here() and (theirs is None or is_clear(theirs))
            wrote_here = not clear and self._keep(STOP)
            if not clear:
                return self._place(STOP, theirs) or wrote_here
            placed = self._place(CLEAR, theirs)
            if placed:
                self._yield_to_a_stop()
            return placed

    def stop(self) -> bool:
        """Stops the client, here first; whether its container was there to be written too. When it
        can't be kept here, the container is stopped all the same, and then that raises."""
        with contextlib.suppress(StopRun):
            # Tried again below, where it raises.
            self._keep(STOP)
        with contextlib.ExitStack() as turn:
            try:
                turn.enter_context(held(self.folder / TURN, STOPS_WAIT))
            except (Busy, OSError):
                # Not swallowed: a stop goes ahead without its turn (rule 35).
                pass
            try:
                self._keep(STOP)
            except StopRun:
                self._write(STOP)
                raise
            return self._write(STOP)

    def clear(self) -> bool:
        """Clears the client's stop, here first; whether its container was there to be written
        too."""
        with self._turn():
            self._keep(CLEAR)
            written = self._write(CLEAR)
            if written:
                self._yield_to_a_stop()
            return written

    def _yield_to_a_stop(self) -> None:
        """Stops the container again when the server's file no longer says clear. A stop that went
        ahead without its turn may have written the container before our clear landed there."""
        if not self.is_clear_here():
            self._write(STOP)

    @contextlib.contextmanager
    def _turn(self) -> Iterator[None]:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with held(self.folder / TURN, OTHERS_WAIT):
                yield
        except OSError as error:
            raise couldnt_check(f"{self.folder}: {type(error).__name__}") from None
        except Busy:
            raise couldnt_check("the Warden's stop is being changed: run this again") from None

    def _in_the_container(self) -> bytes | None:
        return self.server.read_file(self.container, str(WARDENS_STOP_FILE))

    def _keep(self, word: str) -> bool:
        """Keeps `word` here, unless it's kept already; whether it wrote it."""
        text = f"{word}\n".encode()
        if word == CLEAR and self.is_clear_here():
            return False
        try:
            if word == STOP and self.kept.is_file() and self.kept.read_bytes() == text:
                return False
            replace_file(self.kept, text)
        except OSError as error:
            raise couldnt_check(
                f"{self.kept} couldn't be written: {type(error).__name__}"
            ) from None
        return True

    def _place(self, word: str, theirs: bytes | None) -> bool:
        if theirs is not None and theirs.removesuffix(b"\n") == word.encode():
            return False
        self.server.place_file(self.container, WARDENS_STOP_FILE.name, f"{word}\n".encode())
        return True

    def _write(self, word: str) -> bool:
        if self.server.details(self.container) is None:
            return False
        self._place(word, None)
        return True
