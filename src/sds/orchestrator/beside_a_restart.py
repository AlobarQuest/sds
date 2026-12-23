"""Release beside a restart (house rule 4; rule 21).

A restart of a member's app and a deploy or a rollback of it never act at once. "Acting" is
`sds.orchestrator.under_way`'s, the same as house rule 4's lane reads: asked for, not settled, and
only within the time limit of the stage that asked. So the conveyor reads the record before each act
at Release:

- A restart waits while any other work of its member is acting: a deploy, a rollback, or another
  restart.
- Any other work waits while a restart of its member is acting.
- Work that's acting goes on.

And before a rollback asks for its deploy at Watch and report, it waits while a restart of its
member is acting and hasn't read the app's health yet (`why_a_rollback_waits`). After that the
restart only reads, and the rollback is what brings the app back.

Work waits only for work that's acting, which never waits here in turn, so two works never wait on
each other. Work that has asked nothing, stuck or held work, and a backup hold nothing back. Work
past its bound, or that the Warden retries, isn't acting, so it waits for what is before it asks
again. Each wait is under the stage's time limit, past which the alarm raises the work.

Work that can't be read holds back its own member's work, and no other member's. When it can't be
said whose it is, it holds nothing back here: the runner raises it by name on every pass.
"""

from collections.abc import Iterator, Sequence
from datetime import datetime

from sds.orchestrator.entries import Entry
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import first_entry, restart_of, where_it_stands
from sds.orchestrator.under_way import asks_on_the_app, is_acting
from sds.record.member_entries import MemberName
from sds.record.work_list import UnreadWork, WorkList, read_work
from sds.release.restart import is_the_restarts_read


def why_it_waits(
    work: str, entries: Sequence[Entry], works: WorkList, limits: TimeLimits, now: datetime
) -> str | None:
    """Why the work, at Release, waits before its next act there, or None when it doesn't. The
    caller gives work that names its member and isn't a backup. Raises when the record can't be
    read."""
    if is_acting(work, entries, limits, now):
        return None
    is_a_restart = restart_of(work, entries) is not None
    for other, theirs in _the_members_others(work, entries, works):
        if isinstance(theirs, UnreadWork):
            return f"the work waits at Release while {other}, of its member, can't be read"
        their_restart = restart_of(other, theirs) is not None
        if (is_a_restart or their_restart) and is_acting(other, theirs, limits, now):
            what = "the restart " if their_restart else ""
            return f"the work waits at Release while {what}{other}, of its member, is under way"
    return None


def why_a_rollback_waits(
    work: str, entries: Sequence[Entry], works: WorkList, limits: TimeLimits, now: datetime
) -> str | None:
    """Why the work, at Watch and report, waits before its rollback's deploy, or None when it
    doesn't. Raises when the record can't be read."""
    for other, theirs in _the_members_others(work, entries, works):
        if isinstance(theirs, UnreadWork):
            # The app is on the failed release, so a work that can't be read doesn't keep it there.
            # The runner raises that work by name on every pass.
            continue
        if restart_of(other, theirs) is None or not is_acting(other, theirs, limits, now):
            continue
        place = where_it_stands(other, theirs)
        assert place is not None
        if not any(is_the_restarts_read(ask.name) for ask in asks_on_the_app(place, theirs)):
            return f"the rollback waits while the restart {other}, of its member, is under way"
    return None


def _the_members_others(
    work: str, entries: Sequence[Entry], works: WorkList
) -> Iterator[tuple[str, tuple[Entry, ...] | UnreadWork]]:
    """Each other work of the work's member, by name, with its entries or as unread."""
    first = first_entry(work, entries)
    assert first is not None
    member = MemberName(client=first.client, name=first.member)
    for other in sorted(works.works()):
        if other == work:
            continue
        theirs = read_work(works, other)
        if isinstance(theirs, UnreadWork):
            its_member = theirs.member
        else:
            opening = first_entry(other, theirs)
            its_member = opening and MemberName(client=opening.client, name=opening.member)
        if its_member == member:
            yield other, theirs
