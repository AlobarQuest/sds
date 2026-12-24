"""The names a page of a client's works is read by, so that a page reads the works it shows and no
other, however many the record holds.

A `NamesOnAPage` gives the names of one page of every work the record holds an entry about, newest
first: by when each one's first entry was added, then by name. It gives beside them each work that
may wait for a person, whatever page its age puts it on, so none is missed for being old. Which
people is the reader's to say (`WaitsFor`).

Which works may wait is read from which kinds of entry stand where the work stands, never from what
an entry holds: the bodies are JSON, and PostgreSQL refuses to read some text that Python keeps. So
it's more than the works that wait, and never fewer: the reader judges each from its entries
(`sds.record.read_the_record.waits_for`). A work is left out only when what the record holds says it
can't wait:

- for the client: the work stands anywhere but Decide or Verify; at Decide, it holds its line, the
  version's expiry, a cancel, a close, or a stop there; at Verify, it holds no line there, or a
  stop. An exposure's notice is left out once it's marked rotated.
- for the Warden: nothing there is stopped, came to the Warden, is stuck, or is held, and it arrived
  there too late to be past the stage's limit; or it ended there, by its last stage's line, unless
  that says it failed, or by a close or a cancel before Make. Work stopped there is left out only
  for a close before Make, since a cancel that came after the stop may have no effect. A cancel at
  Decide that stands beside Decide's line doesn't leave the work out either, since it may have come
  after the line.

PostgreSQL finds each work from the one before it by the table's primary key, `(work, number)`, and
its last move from its end by the same key. What stands there it finds by the table's other key. So
it reads a few entries of each work, whose bodies never leave the database.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final, Protocol

from sqlalchemy import Engine, text

from sds.orchestrator.entries import (
    FROM_MAKE,
    CameToTheWarden,
    Cancelled,
    Closed,
    Entry,
    Expired,
    Held,
    Moved,
    Outcome,
    StageLine,
    Stopped,
    Stuck,
)
from sds.orchestrator.exposures import EXPOSURE_WORK, MarkedRotated
from sds.orchestrator.stages import LAST, ORDER, Stage

# The most works one page lists.
WORKS_ON_A_PAGE: Final = 50


class WaitsFor(Enum):
    """The person a work waits for."""

    THE_CLIENT = "the client"
    THE_WARDEN = "the Warden"


@dataclass(frozen=True, kw_only=True)
class NamesOnAPage:
    """`names` is the page's, newest first, and none past the last page. `may_wait` is each work
    that may wait for a person, newest first, on whatever page it's listed. `works` counts every
    work the record holds."""

    names: tuple[str, ...]
    may_wait: tuple[str, ...]
    works: int

    @property
    def pages(self) -> int:
        """How many pages the works fill: at least 1, so that a record with none has a page."""
        return max(1, -(-self.works // WORKS_ON_A_PAGE))


class WorkPages(Protocol):
    def page(
        self, number: int, people: frozenset[WaitsFor], arrived_before: Mapping[Stage, datetime]
    ) -> NamesOnAPage:
        """Page `number`, counted from 1, with the works that may wait for any of `people`. Work
        that arrived where it stands before its stage's time in `arrived_before` may be past its
        limit there, so it may wait for the Warden; none is read so for a stage that isn't in it."""
        ...

    def entries(self, work: str) -> Sequence[Entry]:
        """As `sds.orchestrator.record.Record.entries` says."""
        ...


def _holds(kinds: str, and_it: str = "") -> str:
    """Whether the work holds, where it stands, an entry of a kind the parameter `kinds` lists, and
    of which `and_it` is true."""
    return (
        "EXISTS (SELECT FROM record.entries held WHERE held.work = works.work"
        " AND held.stage = place.stage AND held.round = place.round"
        f" AND held.kind = ANY(:{kinds}) {and_it})"
    )


_PAGE: Final = text(f"""
WITH RECURSIVE works AS (
  (SELECT work, at FROM record.entries ORDER BY work, number LIMIT 1)
  UNION ALL
  SELECT later.work, later.at FROM works CROSS JOIN LATERAL (
    SELECT entries.work, entries.at FROM record.entries
     WHERE entries.work > works.work ORDER BY entries.work, entries.number LIMIT 1
  ) later
), may_wait AS (
  SELECT works.work, works.at FROM works LEFT JOIN LATERAL (
    SELECT moved.stage, moved.round, moved.at FROM record.entries moved
     WHERE moved.work = works.work AND moved.kind = :moved ORDER BY moved.number DESC LIMIT 1
  ) place ON true
  WHERE (:for_the_client AND (
      (place.stage = :decide AND NOT {_holds("ends_the_wait_at_decide")})
      OR (place.stage = :verify AND {_holds("line")} AND NOT {_holds("stopped")})
      OR (starts_with(works.work, :notice) AND NOT EXISTS (
        SELECT FROM record.entries mark WHERE mark.work = works.work AND mark.stage = :first
           AND mark.round = 1 AND mark.kind = :marked))
    )) OR (:for_the_warden AND NOT (place.stage = ANY(:before_make) AND {_holds("closed")})
      AND ({_holds("stopped")} OR (
        ({_holds("raised")} OR EXISTS (
          SELECT FROM unnest(CAST(:stages AS text[]), CAST(:times AS timestamptz[]))
            AS late(stage, before) WHERE late.stage = place.stage AND place.at < late.before))
        AND NOT (place.stage = :last AND {_holds("line", "AND held.body->>'outcome' <> :failed")})
        AND NOT (place.stage = ANY(:before_make) AND {_holds("cancelled")} AND NOT {_holds("line")})
      )))
)
SELECT (SELECT count(*) FROM works) AS works,
       ARRAY(SELECT work FROM works ORDER BY at DESC, work LIMIT :size OFFSET :before) AS names,
       ARRAY(SELECT work FROM may_wait ORDER BY at DESC, work) AS may_wait
""")


def _names(*kinds: type[Entry]) -> list[str]:
    return [kind.__name__ for kind in kinds]


_KINDS_AND_STAGES: Final = {
    "moved": Moved.__name__,
    "marked": MarkedRotated.__name__,
    "line": _names(StageLine),
    "stopped": _names(Stopped),
    "ends_the_wait_at_decide": _names(StageLine, Expired, Cancelled, Closed, Stopped),
    "raised": _names(CameToTheWarden, Stuck, Held),
    "closed": _names(Closed),
    "cancelled": _names(Cancelled),
    "failed": Outcome.FAILED.value,
    "notice": EXPOSURE_WORK,
    "first": Stage.INTAKE.value,
    "decide": Stage.DECIDE.value,
    "verify": Stage.VERIFY.value,
    "last": LAST.value,
    "before_make": [stage.value for stage in ORDER if stage not in FROM_MAKE],
}


class PostgresWorkPages:
    """Gives `WorkPages.page` on PostgreSQL, in one statement. It only reads."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def page(
        self, number: int, people: frozenset[WaitsFor], arrived_before: Mapping[Stage, datetime]
    ) -> NamesOnAPage:
        asked = {
            "stages": [stage.value for stage in arrived_before],
            "times": list(arrived_before.values()),
            "size": WORKS_ON_A_PAGE,
            "before": (number - 1) * WORKS_ON_A_PAGE,
            "for_the_client": WaitsFor.THE_CLIENT in people,
            "for_the_warden": WaitsFor.THE_WARDEN in people,
        }
        with self._engine.connect() as connection:
            row = connection.execute(_PAGE, _KINDS_AND_STAGES | asked).one()
        return NamesOnAPage(names=tuple(row.names), may_wait=tuple(row.may_wait), works=row.works)
