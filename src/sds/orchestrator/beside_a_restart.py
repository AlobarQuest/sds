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
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from sds.orchestrator.entries import Entry
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import restart_of, where_it_stands
from sds.orchestrator.under_way import Asks, asks_of, asks_on_the_app, is_acting
from sds.record.member_entries import MemberName
from sds.record.work_list import Gist, UnreadWork, WorkList, member_of
from sds.release.restart import is_the_restarts_read


@dataclass(frozen=True)
class OnTheApp:
    """A work's member, whether it's a restart, what it asked of the member's app and waits on, and,
    for a restart that waits, whether it has read the app's health since it asked."""

    member: MemberName | None
    is_a_restart: bool
    asks: Asks | None
    has_read: bool

    def is_acting(self, limits: TimeLimits, now: datetime) -> bool:
        return self.asks is not None and self.asks.acts(limits, now)


def on_the_app(work: str, entries: Sequence[Entry]) -> OnTheApp:
    is_a_restart, asks = restart_of(work, entries) is not None, asks_of(work, entries)
    has_read = False
    if is_a_restart and asks is not None:
        place = where_it_stands(work, entries)
        assert place is not None
        has_read = any(is_the_restarts_read(ask.name) for ask in asks_on_the_app(place, entries))
    return OnTheApp(member_of(work, entries), is_a_restart, asks, has_read)


ON_THE_APP: Final = Gist("what a work asked of its member's app", on_the_app)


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
        if (is_a_restart or theirs.is_a_restart) and theirs.is_acting(limits, now):
            what = "the restart " if theirs.is_a_restart else ""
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
        if theirs.is_a_restart and not theirs.has_read and theirs.is_acting(limits, now):
            return f"the rollback waits while the restart {other}, of its member, is under way"
    return None


def _the_members_others(
    work: str, entries: Sequence[Entry], works: WorkList
) -> Iterator[tuple[str, OnTheApp | UnreadWork]]:
    """Each other work of the work's member, by name, or as unread."""
    member = member_of(work, entries)
    assert member is not None
    for other, theirs in works.gists(ON_THE_APP).items():
        if other != work and theirs.member == member:
            yield other, theirs
