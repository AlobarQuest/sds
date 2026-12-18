"""Release beside a restart (house rule 4; rule 21).

A restart of a member's app and the member's other work don't act at Release at once. A deploy in
flight means the app is down by plan, and a restart then would act against that plan. So, before a
work's first ask at Release in its round, the conveyor reads the record:

- A restart waits while any other unfinished work of its member stands at Release, apart from a
  restart that hasn't asked there.
- Any work waits while a restart of its member stands at Release and has asked there in its round.

A restart that hasn't asked yields to the other work, and to no restart that hasn't asked either,
so two works never wait on each other. Work at
Make or Verify hasn't touched the app, so it holds nothing back. A backup doesn't touch the app
either, so a backup neither waits nor holds anything back. Work that's finished or ended holds
nothing back. Each wait is under Release's time limit, past which the alarm raises the work.
"""

from collections.abc import Sequence

from sds.orchestrator.entries import Called, Entry
from sds.orchestrator.place import backup_of, first_entry, restart_of, where_it_stands
from sds.orchestrator.stages import Stage
from sds.record.work_list import WorkList


def why_it_waits(work: str, entries: Sequence[Entry], round: int, works: WorkList) -> str | None:
    """Why the work, at Release in `round`, waits before its first ask there, or None when it
    doesn't. The caller gives work that names its member and isn't a backup. Raises when the
    record can't be read."""
    first = first_entry(work, entries)
    assert first is not None
    if _asked(entries, round):
        return None
    is_a_restart = restart_of(work, entries) is not None
    for other in sorted(works.works()):
        if other == work:
            continue
        theirs = tuple(works.entries(other))
        their_first = first_entry(other, theirs)
        if their_first is None or (their_first.client, their_first.member) != (
            first.client,
            first.member,
        ):
            continue
        place = where_it_stands(other, theirs)
        if place is None or place.stage is not Stage.RELEASE:
            continue
        if place.finished or place.ended is not None or backup_of(other, theirs) is not None:
            continue
        their_restart = restart_of(other, theirs) is not None
        if their_restart and _asked(theirs, place.round):
            return f"the work waits at Release while the restart {other}, of its member, is there"
        if is_a_restart and not their_restart:
            return f"the restart waits at Release while {other}, of its member, is at Release"
    return None


def _asked(entries: Sequence[Entry], round: int) -> bool:
    """Whether the work has asked a station at Release in `round`."""
    return any(
        isinstance(entry, Called) and (entry.stage, entry.round) == (Stage.RELEASE, round)
        for entry in entries
    )
