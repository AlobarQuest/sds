"""A record holding many works at once, for the tests of its pages.

Its rows are put in by the statement, not through the record's own add, which takes each entry on
its own: `finished_works` copies one finished work's rows under new names, a minute apart, and
`put_in` adds each entry as its row.
"""

import json
from dataclasses import replace

from sqlalchemy import text

from sds.record.rows import row_of
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.reading.conftest import asked_for, fresh, make_flow, pages, record
from tests.release.conftest import reading_flow

__all__ = ["fresh", "make_flow", "pages", "record"]

COPIED = "work-copied"
MOST_AT_ONCE = 500
COLUMNS = "work, kind, stage, round, name, by_kind, by_name, at, zone, body"
COPIES = text(f"""
INSERT INTO record.entries ({COLUMNS})
SELECT named.work, :kind, :stage, :round, replace(:name, '{COPIED}', named.work), :by_kind,
       :by_name, cast(:at AS timestamptz) + n * interval '1 minute', :zone, cast(:body AS json)
  FROM generate_series(cast(:first AS int), cast(:last AS int)) n
 CROSS JOIN LATERAL (SELECT 'finished-' || lpad(n::text, 5, '0') AS work) named
""")
ROWS = text(f"""
INSERT INTO record.entries ({COLUMNS})
VALUES (:work, :kind, :stage, :round, :name, :by_kind, :by_name, :at, :zone, cast(:body AS json))
""")


def finished(number):
    """The name of the work `finished_works` gives `number`: the higher, the newer."""
    return f"finished-{number:05}"


def _parameters(entry):
    row = row_of(entry)
    return row | {"body": json.dumps(row["body"])}


def finished_work():
    """The entries of one work the client asked for, approved, and accepted, released to its end."""
    flow = reading_flow()
    flow.work = COPIED
    flow.record = InMemoryRecord()
    asked_for(flow)
    flow.run_accepted()
    return flow.record.entries(COPIED)


def finished_works(fresh, many):
    """Put in `many` finished works, numbered from 0, and give how many entries each holds. Then
    PostgreSQL measures the table, as it does by itself in service soon after rows are added, so the
    same record is read the same way in every run; and it says what the load itself read, so that's
    not counted with a later read."""
    rows = [_parameters(entry) for entry in finished_work()]
    with fresh.engine("owner").connect() as connection:
        for first in range(0, many, MOST_AT_ONCE):
            numbers = {"first": first, "last": min(first + MOST_AT_ONCE, many) - 1}
            for row in rows:
                connection.execute(COPIES, row | numbers)
            connection.commit()
        connection.execute(text("ANALYZE record.entries"))
        connection.execute(text("SELECT pg_stat_force_next_flush()"))
        connection.commit()
    return len(rows)


def put_in(fresh, entries):
    with fresh.engine("owner").begin() as connection:
        connection.execute(ROWS, [_parameters(entry) for entry in entries])


def renamed(entries, work):
    """The entries as `work`'s, the name of a request among them its work's too."""
    return [replace(entry, work=work) for entry in entries]
