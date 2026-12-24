"""The works as the runner reads them: each from the record once, and again only when an entry was
added to it, so that a pass stays fast however many finished works the record holds.

`WorksInMemory` meets `sds.record.work_list.WorkList`. Every read of it asks the record which entry
is each work's last (`sds.record.last_entries`), so what it gives is what the record holds then:

- **Work that hasn't changed** since it was read is given from memory.
- **Work that has changed,** or is new, is read again: a lift, a retry, or a reply that comes late
  to a finished work is seen at the next read, whoever added it.
- **A finished work** (`Place.at_its_end`) keeps only its gists, once it's listed again unchanged:
  the few facts each scan needs, never its entries. Any other work keeps its entries too.
- **A work the record no longer holds** leaves the memory at the next list.
- **A work that can't be read** is never kept, so each read tries it again, and says so again.

Nothing is stored, so the first list after a start reads every work, `AT_ONCE` at a time.

Any thread may read it. Two that need the same work at once may each read it, and what either keeps
is right, since it's checked against the record's last entry before it's given.
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import batched
from typing import Any, Final, cast

from sqlalchemy import Engine

from sds.orchestrator.entries import Entry
from sds.orchestrator.place import where_it_stands
from sds.record.errors import UnreadableEntryError
from sds.record.last_entries import LastEntry, last_entries, last_entry
from sds.record.postgres_record import PostgresWorkList, entries_of_each
from sds.record.work_list import Gist, UnreadWork, gist_of, read_work

# The works one statement reads, so that each stays well within the record's time limit.
AT_ONCE: Final = 100


@dataclass(frozen=True)
class _Kept:
    """A work as it was when `last` was its last entry. `entries` is None once only its gists are
    kept."""

    last: LastEntry
    gists: Mapping[Gist[Any], object]
    at_its_end: bool
    entries: tuple[Entry, ...] | None


def _ended(work: str, entries: Sequence[Entry]) -> bool:
    place = where_it_stands(work, entries)
    return place is not None and place.at_its_end


# The memory's own, for what it keeps of a work. One it can't be worked out for keeps its entries.
_ENDED: Final = Gist("whether a work is at its end", _ended)


class WorksInMemory:
    """`gists` are those it keeps. It refuses to give any other."""

    def __init__(self, engine: Engine, gists: Collection[Gist[Any]]) -> None:
        self._engine = engine
        self._list = PostgresWorkList(engine)
        self._gists = tuple(gists)
        self._kept: dict[str, _Kept] = {}

    def works(self) -> tuple[str, ...]:
        return self._list.works()

    def opening(self, work: str) -> Entry | None:
        return self._list.opening(work)

    def entries(self, work: str) -> tuple[Entry, ...]:
        kept = self._kept.get(work)
        with self._engine.connect() as connection:
            if kept is not None and kept.entries is not None:
                if last_entry(connection, work) == kept.last:
                    return kept.entries
            read = entries_of_each(connection, [work]).get(work)
        if isinstance(read, UnreadableEntryError):
            self._kept.pop(work, None)
            raise read
        if read is None:
            self._kept.pop(work, None)
            return ()
        self._kept[work] = self._to_keep(work, *read)
        return read[1]

    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> dict[str, T | UnreadWork]:
        if gist not in self._gists:
            raise LookupError(f"the memory of works doesn't keep the gist {gist.name}")
        found: dict[str, T | UnreadWork] = {}
        for work, kept in sorted(self._now(named).items()):
            if isinstance(kept, UnreadWork):
                found[work] = kept
                continue
            its = kept.gists[gist]
            if isinstance(its, UnreadWork):
                # The error is kept, and a scan may raise it each time, so it starts afresh.
                its.error.with_traceback(None)
            found[work] = cast("T | UnreadWork", its)
        return found

    def _now(self, named: Callable[[str], bool] | None) -> dict[str, _Kept | UnreadWork]:
        """Each work the record holds now, or each that `named` takes. Those that changed are read
        again."""
        with self._engine.connect() as connection:
            lasts = last_entries(connection)
            for work in set(self._kept) - lasts.keys():
                self._kept.pop(work, None)
            asked = [work for work in lasts if named is None or named(work)]
            now: dict[str, _Kept | UnreadWork] = {
                work: kept for work in asked if (kept := self._unchanged(work, lasts[work]))
            }
            changed = [work for work in asked if work not in now]
            unread: list[str] = []
            for works in batched(changed, AT_ONCE):
                for work, read in entries_of_each(connection, works).items():
                    if isinstance(read, UnreadableEntryError):
                        unread.append(work)
                    else:
                        now[work] = self._keep(work, self._to_keep(work, *read))
        for work in unread:
            alone = self._read_alone(work)
            if alone is not None:
                now[work] = alone
        return now

    def _unchanged(self, work: str, last: LastEntry) -> _Kept | None:
        """The work as it's kept, or None when it isn't, or has changed."""
        kept = self._kept.get(work)
        if kept is None or kept.last != last:
            return None
        return kept if kept.entries is None else self._keep(work, kept)

    def _keep(self, work: str, kept: _Kept) -> _Kept:
        """Keep the work, without its entries when it's at its end."""
        self._kept[work] = kept = replace(kept, entries=None) if kept.at_its_end else kept
        return kept

    def _read_alone(self, work: str) -> _Kept | UnreadWork | None:
        """A work that couldn't be read with the others, read for whose it is, and logged there.
        None once the record holds it no longer."""
        read = read_work(self, work)
        return read if isinstance(read, UnreadWork) else self._kept.get(work)

    def _to_keep(self, work: str, last: LastEntry, entries: tuple[Entry, ...]) -> _Kept:
        gists = {gist: gist_of(gist, work, entries) for gist in self._gists}
        return _Kept(last, gists, gist_of(_ENDED, work, entries) is True, entries)
