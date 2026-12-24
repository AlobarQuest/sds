"""A member's standing holds on dependency updates (rule 36, HQ decision D-156).

A hold holds its work, and for a dependency update it holds the update too, until the Warden lifts
it. `held_updates_of` takes one work's name and its entries, and gives that work's standing held
updates: one for each round with a `Held` and no `Lifted` at that round. Work closed or cancelled
still gives its update, since a close or a cancel isn't a lift. The update is the dependency, by
name and new version, that the work's proposal versions name; work whose versions name none gives
nothing, as a client's request starts fresh.

`HeldUpdatesOnTheRecord` reads a `WorkList` for one member, named by the work's first entry, and
gives every standing held update of that member's works. It only reads. Work whose first entry
names another member is ruled out. Where it can't say whether a work that may be the member's holds
an update, it raises, so couldn't check is never "not held": the member's work whose entries can't
all be read, or such work that can't say whose it is, which stops every member's read; the
member's held work whose versions name more than one update, or held work with no first entry that
names its member. No error repeats a dependency's name or version, which came from outside SDS
(rule 30): it names the work and the round.

`holds` says whether a member's held updates hold one dependency update: the same dependency by
its exact name, and the same new version by SemVer precedence, build metadata ignored (D-159). A
held version of that name that can't be read raises, so couldn't check is never "not held". The
check at Propose reads the holds through `ReadsHeldUpdates` and ends the work when `holds` says so.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Final, Protocol

from sds.orchestrator.entries import Entry, Held, Lifted, Proposed
from sds.orchestrator.says_why import SaysWhyError
from sds.propose.dependency import Dependency
from sds.record.member_entries import MemberName
from sds.record.work_list import Gist, UnreadWork, WorkList, member_of
from sds.verify.major_version import same_precedence


@dataclass(frozen=True, kw_only=True)
class HeldUpdate:
    """The update a work's hold at `round` holds: `dependency` by name, moved to `new`."""

    work: str
    round: int
    dependency: str
    new: str


class HoldUnread(Enum):
    MORE_THAN_ONE_UPDATE = "its proposal versions name more than one update"
    NO_MEMBER = "it has no first entry that names its member"


class HoldUnreadError(SaysWhyError):
    """A held work's update can't be read. `work`, `round`, and `case` are fields, so no caller
    reads them out of the message. It says why in fixed words, without the held work."""

    def __init__(self, work: str, round: int, case: HoldUnread) -> None:
        super().__init__(
            f"work {work}, held in round {round}, can't be read: {case.value}",
            (f"a held work's update can't be read: {case.value}",),
        )
        self.work = work
        self.round = round
        self.case = case


def held_updates_of(work: str, entries: Sequence[Entry]) -> tuple[HeldUpdate, ...]:
    """The work's standing held updates, in round order."""
    if any(entry.work != work for entry in entries):
        raise ValueError(f"the record gave entries about work that isn't {work}")
    rounds = _standing_rounds(entries)
    if not rounds:
        return ()
    if member_of(work, entries) is None:
        raise HoldUnreadError(work, rounds[0], HoldUnread.NO_MEMBER)
    updates = {
        (entry.version.dependency.name, entry.version.dependency.new)
        for entry in entries
        if isinstance(entry, Proposed) and entry.version.dependency is not None
    }
    if not updates:
        return ()
    if len(updates) > 1:
        raise HoldUnreadError(work, rounds[0], HoldUnread.MORE_THAN_ONE_UPDATE)
    [(dependency, new)] = updates
    return tuple(
        HeldUpdate(work=work, round=round, dependency=dependency, new=new) for round in rounds
    )


def holds(updates: Iterable[HeldUpdate], dependency: Dependency) -> bool:
    """Whether one of `updates` holds `dependency`'s update. Raises `CouldntCheckError` when the
    new version of a held update for the same dependency can't be read."""
    return any(
        update.dependency == dependency.name and same_precedence(update.new, dependency.new)
        for update in updates
    )


def _standing_rounds(entries: Sequence[Entry]) -> list[int]:
    held = {entry.round for entry in entries if isinstance(entry, Held)}
    lifted = {entry.round for entry in entries if isinstance(entry, Lifted)}
    return sorted(held - lifted)


class ReadsHeldUpdates(Protocol):
    def held_updates(self, member: MemberName) -> tuple[HeldUpdate, ...]:
        """Every standing held update of the member's works. Raises when the entries of a
        work that may be the member's can't be read, or can't say what it holds, so a work it can't
        see is never "not held"."""
        ...


@dataclass(frozen=True)
class _Holds:
    """A work's member, and its standing held updates, or the round and the case of a hold that
    can't be read."""

    member: MemberName | None
    updates: tuple[HeldUpdate, ...] = ()
    unread: tuple[int, HoldUnread] | None = None


def _holds(work: str, entries: Sequence[Entry]) -> _Holds:
    member = member_of(work, entries)
    try:
        return _Holds(member, held_updates_of(work, entries))
    except HoldUnreadError as error:
        # Not swallowed: kept, and raised for each member whose the work may be.
        return _Holds(member, unread=(error.round, error.case))


HOLDS: Final = Gist("a work's standing held updates", _holds)


class HeldUpdatesOnTheRecord:
    """Meets `ReadsHeldUpdates`, from a `WorkList`. It only reads."""

    def __init__(self, work_list: WorkList) -> None:
        self._work_list = work_list

    def held_updates(self, member: MemberName) -> tuple[HeldUpdate, ...]:
        """In order of work, then round, so that reading twice gives the same answer."""
        found = []
        for work, its in self._work_list.gists(HOLDS).items():
            if isinstance(its, UnreadWork):
                if its.may_be_of(member):
                    raise its.error
                continue
            # Work that names another member is ruled out; work that names none can't be.
            if its.member not in (member, None):
                continue
            if its.unread is not None:
                raise HoldUnreadError(work, *its.unread)
            found.extend(its.updates)
        return tuple(found)
