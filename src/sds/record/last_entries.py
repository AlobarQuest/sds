"""Each work's last entry, found without reading the work: its number and what added it.

The two say whether a work has changed. `number` counts a work's entries, and is given under a lock
held until the entry is committed, so a later entry of one work always has a higher one. `added_by`
is PostgreSQL's own number for the transaction that added the row (`xmin`). It tells a work the
Warden deleted from another that began under the same name and has grown as long.

PostgreSQL finds each work from the one after it by the table's primary key, `(work, number)`, from
its end. So it reads one entry or so of each work, however many each holds, and no entry's body.
"""

from typing import Final, NamedTuple

from sqlalchemy import Connection, text


class LastEntry(NamedTuple):
    number: int
    added_by: str


_EACH: Final = text("""
WITH RECURSIVE works AS (
  (SELECT work, number, xmin::text AS added_by FROM record.entries
    ORDER BY work DESC, number DESC LIMIT 1)
  UNION ALL
  SELECT before.work, before.number, before.added_by FROM works CROSS JOIN LATERAL (
    SELECT entries.work, entries.number, entries.xmin::text AS added_by FROM record.entries
     WHERE entries.work < works.work ORDER BY entries.work DESC, entries.number DESC LIMIT 1
  ) before
)
SELECT work, number, added_by FROM works
""")
_ONE: Final = text(
    "SELECT number, xmin::text AS added_by FROM record.entries"
    " WHERE work = :work ORDER BY number DESC LIMIT 1"
)


def last_entries(connection: Connection) -> dict[str, LastEntry]:
    """The last entry of every work the record holds an entry about, in no set order."""
    return {row.work: LastEntry(row.number, row.added_by) for row in connection.execute(_EACH)}


def last_entry(connection: Connection, work: str) -> LastEntry | None:
    """The work's last entry, or None when the record holds none about it."""
    row = connection.execute(_ONE, {"work": work}).one_or_none()
    return None if row is None else LastEntry(row.number, row.added_by)
