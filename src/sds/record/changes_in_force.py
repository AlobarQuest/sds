"""Which of a member's directives, version limits, and house rules' switches is in force: the newest
change of each subject, for every reader of them (rules 7, 8, and 28).

The newest is the last in the record's own order, never by a time or a number an entry holds. A
`DirectiveSet` and a `VersionLimitSet` count as a change of their subject, which turns the directive
on or sets the limit. A subject with no change is as it was before there were any: no directive, no
version limit, and the house rule on.

Each reader of the entries raises what the record raised, so a record that can't be read is never
read as no change. `turned_off_for` reads the record too, for a lane that acts under one house rule,
and gives `Unread` for it.
"""

from collections.abc import Sequence

from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.directives import Directive
from sds.members_and_directives.people import Member
from sds.members_and_directives.version_limits import VersionLimit
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_parts import (
    Change,
    DirectiveChanged,
    DirectiveSet,
    HouseRuleSwitched,
    VersionLimitChanged,
    VersionLimitSet,
)
from sds.record.member_record import MemberRecord


def _newest[E: MemberEntry](entries: Sequence[MemberEntry], *kinds: type[E]) -> tuple[E, ...]:
    """The last entry of `kinds` for each subject."""
    found: dict[str, E] = {}
    for entry in entries:
        if isinstance(entry, kinds):
            found[_subject(entry)] = entry
    return tuple(found.values())


def _subject(entry: MemberEntry) -> str:
    """A first entry's name is its subject; a change's holds its number too."""
    return entry.subject if isinstance(entry, Change) else entry.name


def directives_on(entries: Sequence[MemberEntry], member: Member) -> tuple[Directive, ...]:
    return tuple(
        entry.directive(member)
        for entry in _newest(entries, DirectiveSet, DirectiveChanged)
        if isinstance(entry, DirectiveSet) or entry.on
    )


def limits_set(entries: Sequence[MemberEntry], member: Member) -> tuple[VersionLimit, ...]:
    limits = (
        entry.limit(member) for entry in _newest(entries, VersionLimitSet, VersionLimitChanged)
    )
    return tuple(limit for limit in limits if limit is not None)


def rules_turned_off(entries: Sequence[MemberEntry]) -> tuple[int, ...]:
    """The numbers of the house rules turned off for the member."""
    return tuple(entry.rule for entry in _newest(entries, HouseRuleSwitched) if not entry.on)


def turned_off_for(record: MemberRecord, member: MemberName, rule: int) -> bool | Unread:
    """Whether the record says that house rule `rule` is turned off for the member. `Unread` is
    neither: compare the answer with `is`. Its reason names an error by its type, never its text,
    which can hold a row's."""
    try:
        return rule in rules_turned_off(record.entries(member))
    except Exception as error:
        # Not swallowed: couldn't check, with its reason.
        why = type(error).__name__
        return Unread(f"whether house rule {rule} is on: {why} couldn't be checked")
