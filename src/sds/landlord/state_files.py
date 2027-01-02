"""Which of the landlord's own files go into a copy of its state (`state_copy`): a list the code
declares, never whatever is on its volume.

- The client list and its last good copy (`client_list`), the credentials' hashes (`credentials`)
  and when each was made (`credential_times`),
  the buckets file (`backup_settings`), the journals (`journal`), and the note of the running
  release (`release_note`), each by its own name's shape.
- Any other file, or folder, is left out and named, but the landlord's own locks, dumps, and note of
  its last good copy, which are known. So is a file that's a client's or the landlord's own R2
  credential, or one that a setting names as a placed secret, by its path or by the file itself,
  whatever its name.
- A symlink is never followed. A journal's folder that is one, or isn't a folder, makes no
  copy, since a copy without its records would look whole.
- An app the landlord builds is in two records, what was created and where it's built from, and one
  whose build was moved in a third, its move's. A copy never gives the client an app without the
  source that it had, or a move at rest that the other two don't agree with (`_apps_records`).
  No ask waits for a copy.
- Each file is replaced whole by the code that writes it (`replace_file`), and is read here from one
  open file, so it's a whole old one or a whole new one. One removed meanwhile is left out.

A state with no client list or no hashes makes no copy: it isn't one a landlord could start on.
"""

import os
import stat
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.client_list import KEPT, LOCK
from sds.landlord.credential_times import times_beside
from sds.landlord.journal import (
    APP_SOURCES,
    BACKUPS,
    BUILD_MOVES,
    CREATED,
    LOCK_SUFFIX,
    MIGRATIONS,
    MOVES,
    RESTARTS,
    RESTORES,
    TAKE_OVERS,
)
from sds.landlord.launches import is_a_launch_name
from sds.landlord.logs import log
from sds.landlord.release_note import RELEASE_NOTE

# The landlord's note of its last good copy, in its state folder.
COPIED: Final = "state-copied.json"
RECORD: Final = ".json"
# The journals whose records are each named by a client and an ask id, an app's uuid, or an app's or
# a database's name.
BY_CLIENT: Final = (
    APP_SOURCES,
    RESTARTS,
    BACKUPS,
    MIGRATIONS,
    TAKE_OVERS,
    MOVES,
    BUILD_MOVES,
    RESTORES,
)
# The journals whose records say together who builds an app, and which application it is.
OF_AN_APP: Final = (BUILD_MOVES, CREATED, APP_SOURCES)
# How often those are read, before a copy is given up because an app's move goes on meanwhile.
READS: Final = 5
# What `take_over` holds while it runs.
TAKE_OVER_LOCK: Final = "take-over.lock"
# What `hold_moves` holds across each read of the moves' records and what it does for them.
MOVES_LOCK: Final = "moves.lock"
_OPEN_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


class StateFailed(Exception):
    """No good copy of the landlord's state was made. The message says why, and holds no secret."""


@dataclass(frozen=True)
class StateFiles:
    """Where the landlord's files are, as its settings give them. `secrets` are the files placed for
    it that its settings name."""

    state: Path
    clients: Path
    hashes: Path
    buckets: Path
    dumps: Path
    secrets: frozenset[Path]

    @property
    def folder(self) -> Path:
        """The folder a copy is of, and each path in it is under: the state volume's."""
        holding = {self.clients.parent, self.hashes.parent, self.buckets.parent}
        if holding == {self.state}:
            return self.state
        if holding <= {self.state, self.state.parent}:
            return self.state.parent
        raise StateFailed("the list, the hashes, or the buckets file isn't beside the state folder")

    def each(
        self, credentials: Collection[Path], left_out: list[str]
    ) -> Iterator[tuple[str, bytes]]:
        """Each file that goes in, by its path in the folder, and its content, the hashes last: a
        restore puts them in place in this order, and without the hashes no ask is answered. What's
        left out is added to `left_out`."""
        never = _Never({*self.secrets, *credentials})
        found, hashes = set(), None
        for path, content in self._walked(self.folder, never, left_out):
            found.add(path)
            if path == self.hashes:
                hashes = content
            else:
                yield str(path.relative_to(self.folder)), content
        if self.clients not in found or hashes is None:
            missing = self.clients if self.clients not in found else self.hashes
            raise StateFailed(f"the state has no {missing.name} to copy")
        yield str(self.hashes.relative_to(self.folder)), hashes

    def _walked(
        self, folder: Path, never: "_Never", left_out: list[str]
    ) -> Iterator[tuple[Path, bytes]]:
        named = {self.state / each for each in (LOCK, TAKE_OVER_LOCK, MOVES_LOCK)}
        locks = {*named, Path(f"{self.hashes}.lock")}
        known = {self.dumps, self.state / COPIED, *locks}

        def leave_out(path: Path, mark: str = "") -> None:
            of_an_app = path.parent == self.state / BUILD_MOVES and path.suffix == LOCK_SUFFIX
            if path not in known and not of_an_app:
                left_out.append(f"{path.relative_to(self.folder)}{mark}")

        try:
            for at, folders, names, descriptor in os.fwalk(folder, onerror=_raised):
                here = Path(at)
                inside = self._journals(here, (*folders, *names))
                if any(not stat.S_ISDIR(_mode(name, descriptor)) for name in inside):
                    raise StateFailed(f"one of {', '.join(sorted(inside))} isn't a folder")
                for name in sorted(set(folders) - inside):
                    leave_out(here / name, "/")
                folders[:] = sorted(each for each in inside if each not in OF_AN_APP)
                for path in (here / name for name in sorted(names)):
                    content = self._taken(path, descriptor, never)
                    if content is None:
                        leave_out(path)
                    else:
                        yield path, content
                if here == self.state:
                    yield from self._apps_records(never, left_out)
        except OSError as error:
            raise StateFailed(f"the state can't be read: {type(error).__name__}") from None

    def _taken(self, path: Path, folder: int, never: "_Never") -> bytes | None:
        """What the file in the open `folder` holds, or None for one that doesn't go in."""
        if not self._goes_in(path) or not stat.S_ISREG(_mode(path.name, folder)):
            return None
        return _content(path, folder, never)

    def _apps_records(self, never: "_Never", left_out: list[str]) -> Iterator[tuple[Path, bytes]]:
        """The files of `OF_AN_APP`, which belong together though asks and a move go on meanwhile.

        A create writes an app's source before it writes its uuid, and one that made nothing has no
        uuid to lose. So what was created is read first, and each app with a uuid there has its
        source after it. A move, and its way back, change both records only between two writes of
        the move's own, each with its time. So with the moves' records the same before and after, an
        app whose move is at rest had neither changed. One whose move is under way is finished by
        the same command, run again, whichever of the two it finds."""
        for _ in range(READS):
            left: list[str] = []
            moves, created, sources = (self._records_in(each, never, left) for each in OF_AN_APP)
            if self._records_in(BUILD_MOVES, never, []) == moves:
                left_out += left
                yield from (moves | created | sources).items()
                return
        raise StateFailed("an app's move to the landlord's build went on while it was read")

    def _records_in(self, journal: str, never: "_Never", left_out: list[str]) -> dict[Path, bytes]:
        """Each file in the journal's folder that goes in; none when there's no folder yet."""
        folder = self.state / journal
        if not _mode(str(folder)):
            return {}
        return dict(self._walked(folder, never, left_out))

    def _journals(self, here: Path, given: Collection[str]) -> set[str]:
        """Those of `given`, names in `here`, that are the journals' folders."""
        journals = {self.state, *(self.state / each for each in (CREATED, *BY_CLIENT))}
        return {name for name in given if here / name in journals}

    def _goes_in(self, path: Path) -> bool:
        kept = {self.state / KEPT, self.state / RELEASE_NOTE, times_beside(self.hashes)}
        if path in {self.clients, self.hashes, self.buckets} | kept:
            return True
        if path.suffix != RECORD:
            return False
        if path.parent == self.state:
            return is_a_launch_name(path.stem)
        client, _, rest = path.stem.partition(".")
        named = is_a_name(client) and is_a_name(rest)
        if path.parent == self.state / CREATED:
            # An older record is named by its resource alone (`journal`).
            return named or is_a_name(path.stem)
        return named and path.parent in {self.state / each for each in BY_CLIENT}


class _Never:
    """The files never read, by their paths, and by the files those lead to now, so a second name
    for one is known too."""

    def __init__(self, paths: Collection[Path]) -> None:
        self._paths = {os.path.abspath(each) for each in paths}
        self._files = set()
        for each in paths:
            try:
                found = os.stat(each)
            except FileNotFoundError:
                # Not swallowed: a file that isn't there holds no secret to leave out, and its path
                # is still never read.
                continue
            except OSError as error:
                # Not swallowed: its path is still never read, and the log says that a second name
                # for it wouldn't be known.
                name = type(error).__name__
                log("a secret's file can't be looked at", file=str(each), error=name)
                continue
            self._files.add((found.st_dev, found.st_ino))

    def holds(self, path: Path, opened: os.stat_result) -> bool:
        by_file = (opened.st_dev, opened.st_ino) in self._files
        return by_file or os.path.abspath(path) in self._paths


def _raised(error: OSError) -> None:
    """A folder that can't be listed: `os.fwalk` would pass over it as if it were empty."""
    raise error


def _mode(name: str, folder: int | None = None) -> int:
    """The mode of `name`, in the open `folder` if it's given, a symlink's own; 0 when it's gone."""
    try:
        return os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode
    except FileNotFoundError:
        # Not swallowed: a file removed since the folder was listed is no file, which 0 says.
        return 0


def _content(path: Path, folder: int, never: _Never) -> bytes | None:
    """What the file holds, or None for one that's never read, or that's gone."""
    try:
        descriptor = os.open(path.name, _OPEN_FLAGS, dir_fd=folder)
    except FileNotFoundError:
        # Not swallowed: a record removed since the folder was listed is no longer the state's.
        return None
    with os.fdopen(descriptor, "rb") as file:
        return None if never.holds(path, os.fstat(descriptor)) else file.read()
