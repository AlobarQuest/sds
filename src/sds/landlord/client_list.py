"""Which list the landlord uses (`clients`), read again at each ask, so a change to it needs no
restart, and never one that's bad.

The list in place is the file the settings name. It's good when it's of its shape and nothing on it,
with the landlord's own records of what it created and the public names SDS's own containers call
(`served_here`), is held twice (`held_twice`). A good one is
copied whole into the landlord's state folder, `KEPT`, and from then on it's the one in use: the
last good list, which a restart finds there too. A bad one, however it got there, is never used:
the last good one stays in use, the log says once what's wrong with the file in place, and the
landlord isn't ready (`in_place`) until it's mended. With no good list ever read, every ask is
couldn't check (rule 32).

Each ask reads one list, whole. A good list that can't be kept isn't used, and neither is the older
one, which may give what the new one took away: that's couldn't check.

A record of a create is written here too (`write_created`), so one that would name what another
client holds is refused before it's written (rule 18); and so is a new list (`change`), which
`change_list` gives. Each holds one lock, a file's, across its check and its write, since that
command is another process. A change keeps the new list as the last good one too, once it's in
place, so nothing it took away can come back.
"""

import fcntl
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from sds.checks.result import Answer, Result
from sds.landlord.clients import Client, ListError, clients_from, read_list
from sds.landlord.created import Created, read_created, with_created
from sds.landlord.held_twice import held_twice
from sds.landlord.journal import Journal, JournalError
from sds.landlord.logs import log
from sds.landlord.replace_file import replace_file

KEPT: Final = "last-good-clients.toml"
LOCK: Final = "clients.lock"
CHECK: Final = "the list in place"


def good_clients(given: bytes, created: Created, served_here: Collection[str]) -> dict[str, Client]:
    """The clients the list `given` holds, or `ListError` naming every problem with it, `created`
    and `served_here` counted."""
    clients = clients_from(given)
    if problems := held_twice(clients, created, served_here):
        raise ListError(*problems)
    return clients


class ClientList:
    def __init__(
        self, path: Path, state: Path, journal: Journal, served_here: Collection[str]
    ) -> None:
        self._path = path
        self._kept = state / KEPT
        self._journal = journal
        self._served_here = served_here
        self._lock = state / LOCK
        self._said: tuple[str, ...] = ()

    def read(self) -> dict[str, Client]:
        """Each client's resources by the list in use, with what the landlord created for it."""
        with self._held():
            created = read_created(self._journal)
            return with_created(self._in_use(created), created)

    def write_created(self, name: str, record: Mapping[str, Any]) -> None:
        """Records the created resource `name`, unless the record would name what another client
        holds, or a name already given: `JournalError`, and nothing is written."""
        with self._held():
            created = read_created(self._journal)
            # The list is judged without the new record, so a refusal is the record's, not its.
            recorded = {**created, name: record}
            if problems := held_twice(self._in_use(created), recorded, self._served_here):
                raise JournalError(f"a create can't be recorded: {'; '.join(problems)}")
            self._journal.write_created(name, dict(record))

    def change(self, given: bytes) -> bool:
        """Puts the list `given` in place when all of it is good; whether it's another one than was
        there. `ListError` names every problem, and an `OSError` is a list not put in place. A
        `JournalError` may be one in place that isn't kept as the last good one yet: the same change
        made again keeps it, and so does the next ask."""
        with self._held():
            good_clients(given, read_created(self._journal), self._served_here)
            another = not self._path.exists() or self._path.read_bytes() != given
            if another:
                replace_file(self._path, given)
            self._keep(given)
            return another

    def in_place(self) -> Result:
        """Whether the file in place is a good list, and so the one in use."""
        try:
            with self._held():
                self._take(read_created(self._journal))
        except ListError as error:
            # Not swallowed: the file in place is bad, which the answer says.
            return Result(CHECK, Answer.FAILED, str(error))
        except JournalError as error:
            # Not swallowed: a list is good only beside the records, so this couldn't check it.
            return Result(CHECK, Answer.COULDNT_CHECK, str(error))
        return Result(CHECK, Answer.PASSED)

    @contextmanager
    def _held(self) -> Iterator[None]:
        """Holds the lock, against this landlord's other asks and the command alike."""
        try:
            lock = self._lock.open("a")
        except OSError as error:
            raise JournalError(f"the list's lock can't be opened: {type(error).__name__}") from None
        with lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _in_use(self, created: Created) -> dict[str, Client]:
        try:
            return self._take(created)
        except ListError as error:
            # Not swallowed: `_take` logged it, and the last good list stays in use.
            in_place = error
        try:
            return good_clients(read_list(self._kept), created, self._served_here)
        except ListError:
            raise ListError("there's no good list to use", *in_place.problems) from None

    def _take(self, created: Created) -> dict[str, Client]:
        """The clients on the list in place, kept as the last good one, or `ListError`, logged when
        it isn't what was logged last."""
        try:
            given = read_list(self._path)
            clients = good_clients(given, created, self._served_here)
        except ListError as error:
            if error.problems != self._said:
                log("the list in place is bad, and isn't used", problems=list(error.problems))
                self._said = error.problems
            raise
        self._said = ()
        self._keep(given)
        return clients

    def _keep(self, given: bytes) -> None:
        try:
            if self._kept.is_file() and self._kept.read_bytes() == given:
                return
            replace_file(self._kept, given)
        except OSError as error:
            raise JournalError(f"the list can't be kept: {type(error).__name__}") from None
