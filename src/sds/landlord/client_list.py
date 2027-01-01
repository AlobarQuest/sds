"""Which list the landlord uses (`clients`), read again at each ask, so a change to it needs no
restart, and never one that's bad.

The list in place is the file the settings name. It's good when it's of its shape and nothing on it,
with the landlord's own records of what it created and the public names SDS's own containers call
(`served_here`), is held twice (`held_twice`). A good one is
copied whole into the landlord's state folder, `KEPT`, and from then on it's the one in use: the
last good list, which a restart finds there too. A bad one, however it got there, never replaces it:
the last good one stays in use, the log says once what's wrong with the file in place, and the
landlord isn't ready (`in_place`) until it's mended. With no list of its shape to use, every ask is
couldn't check (rule 32).

The last good list can clash too, with what it was good beside once: the landlord's records, when
an older copy of them is put back, or `served_here`. It stays in use, and only the clients in the
clash are refused, each of their asks couldn't check with the clash as its reason (`Clients`), since
an ask by a name or a uuid held twice could reach either. The other clients' asks go on. With no
list kept, the one in place is used the same way when a clash is all that's wrong with it.

A record of a create that's damaged is its client's alone (`created`): each of that client's asks is
couldn't check with the damage as its reason, and the others' go on, by the list kept as the last
good one. A list in place that isn't that one can't be checked against a damaged record, which may
hold what it gives, so it's couldn't check for every client, and `change` puts none in place. So
does a damaged record of a move to the landlord's build (`build_moves`), while every ask goes on but
those of that app.

Each ask reads one list, whole. A good list that can't be kept isn't used, and neither is the older
one, which may give what the new one took away: that's couldn't check.

A record of a create is written here too (`write_created`), so one that would name what another
client holds is refused before it's written (rule 18); and so is a new list (`change`), which
`change_list` gives. Each holds one lock, a file's, across its check and its write, since that
command is another process. A change keeps the new list as the last good one too, once it's in
place, so nothing it took away can come back.
"""

import fcntl
from collections.abc import Collection, ItemsView, Iterator, Mapping, ValuesView
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from sds.checks.result import Answer, Result
from sds.landlord.build_moves import check_none_damaged, held_apps
from sds.landlord.clients import Client, ListError, clients_from, read_list
from sds.landlord.created import Created, Records, read_records, with_created
from sds.landlord.held_twice import NONE, Clash, held_twice
from sds.landlord.journal import CLIENT, Journal, JournalError
from sds.landlord.logs import log
from sds.landlord.replace_file import replace_file

KEPT: Final = "last-good-clients.toml"
LOCK: Final = "clients.lock"
CHECK: Final = "the list in place"


class Clients(Mapping[str, Client]):
    """Each listed client's resources, by its name. Asked for a client in a clash, it raises
    `ListError` with the reason. All of them, those too, are in `values` and `items`: what a refused
    client holds is still held."""

    def __init__(self, listed: Mapping[str, Client], clashes: Collection[Clash] = ()) -> None:
        self._listed = listed
        self._clashes = clashes

    def __getitem__(self, name: str) -> Client:
        if problems := [each.problem for each in self._clashes if name in each.clients]:
            raise ListError(*problems)
        return self._listed[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._listed)

    def __len__(self) -> int:
        return len(self._listed)

    def values(self) -> ValuesView[Client]:
        return self._listed.values()

    def items(self) -> ItemsView[str, Client]:
        return self._listed.items()

    def with_created(self, created: Created) -> "Clients":
        return Clients(with_created(self._listed, created), self._clashes)


def good_clients(
    given: bytes, created: Created, served_here: Collection[str], also: Mapping[str, str] = NONE
) -> dict[str, Client]:
    """The clients the list `given` holds, or `ListError` naming every problem with it, `created`,
    `served_here`, and `also` counted, as `held_twice` takes them."""
    clients = clients_from(given)
    if clashes := held_twice(clients, created, served_here, also):
        raise ListError(*(each.problem for each in clashes))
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

    def read(self) -> Clients:
        """Each client's resources by the list in use, with what the landlord created for it, and
        the clients refused for a clash."""
        with self._held():
            records = read_records(self._journal)
            return self._in_use(records).with_created(records.whole)

    def write_created(self, name: str, record: Mapping[str, Any], *, is_new: bool = False) -> None:
        """Records the created resource `name`, unless the record would name what another client
        holds, or a name already given: `JournalError`, and nothing is written. One that `is_new`
        never takes the place of a record that's there, which another process may have written."""
        with self._held():
            records = read_records(self._journal)
            created = records.for_client(record[CLIENT])
            if name in records.damaged:
                raise JournalError("a create can't be recorded: a damaged record holds its name")
            if is_new and name in records.whole:
                raise JournalError("a create can't be recorded: another record holds its name")
            # The list is judged without the new record, so a refusal is the record's, not its.
            clients, recorded = self._in_use(records), {**created, name: record}
            also = held_apps(self._journal)
            before = held_twice(clients, created, self._served_here, also)
            clashes = held_twice(clients, recorded, self._served_here, also)
            # A clash that's there already is between others, and holds up no one else's create.
            if problems := [each.problem for each in clashes if each not in before]:
                raise JournalError(f"a create can't be recorded: {'; '.join(problems)}")
            self._journal.write_created(name, dict(record))

    def change(self, given: bytes) -> bool:
        """Puts the list `given` in place when all of it is good; whether it's another one than was
        there. `ListError` names every problem, and an `OSError` is a list not put in place. A
        `JournalError` may be one in place that isn't kept as the last good one yet: the same change
        made again keeps it, and so does the next ask."""
        with self._held():
            created = read_records(self._journal).for_everyone()
            check_none_damaged(self._journal)
            good_clients(given, created, self._served_here, held_apps(self._journal))
            another = not self._path.exists() or self._path.read_bytes() != given
            if another:
                replace_file(self._path, given)
            self._keep(given)
            return another

    def in_place(self) -> Result:
        """Whether the file in place is a good list, and so the one in use."""
        try:
            with self._held():
                records = read_records(self._journal)
                records.for_everyone()
                check_none_damaged(self._journal)
                self._take(records)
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

    def _in_use(self, records: Records) -> Clients:
        damaged = [
            Clash(each.problem, frozenset({each.client})) for each in records.damaged.values()
        ]
        try:
            return Clients(self._take(records), damaged)
        except ListError as error:
            # Not swallowed: `_take` logged it, and the last good list stays in use.
            in_place = error
        # One never kept can't be checked against a damaged record.
        for path in (self._kept,) if damaged else (self._kept, self._path):
            try:
                clients = clients_from(read_list(path))
            except ListError:
                # Not swallowed: with neither of its shape, the error below says what's wrong.
                continue
            clashes = held_twice(
                clients, records.whole, self._served_here, held_apps(self._journal)
            )
            return Clients(clients, (*clashes, *damaged))
        raise ListError("there's no good list to use", *in_place.problems)

    def _take(self, records: Records) -> dict[str, Client]:
        """The clients on the list in place, kept as the last good one, or `ListError`, logged when
        it isn't what was logged last. `JournalError` for one not kept yet while a record is
        damaged."""
        try:
            given = read_list(self._path)
            clients = good_clients(
                given, records.whole, self._served_here, held_apps(self._journal)
            )
        except ListError as error:
            if error.problems != self._said:
                log("the list in place is bad, and isn't used", problems=list(error.problems))
                self._said = error.problems
            raise
        self._said = ()
        if not self._is_kept(given):
            if records.damaged:
                raise JournalError("a damaged record means the new list in place can't be checked")
            check_none_damaged(self._journal)
        self._keep(given)
        return clients

    def _is_kept(self, given: bytes) -> bool:
        try:
            return self._kept.is_file() and self._kept.read_bytes() == given
        except OSError as error:
            raise JournalError(f"the list kept can't be read: {type(error).__name__}") from None

    def _keep(self, given: bytes) -> None:
        if self._is_kept(given):
            return
        try:
            replace_file(self._kept, given)
        except OSError as error:
            raise JournalError(f"the list can't be kept: {type(error).__name__}") from None
