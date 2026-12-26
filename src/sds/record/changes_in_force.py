"""Which of a member's directives, version limits, and house rules' switches is in force: the newest
change of each subject, for every reader of them (rules 7, 8, and 28).

The newest is the last in the record's own order, never by a time or a number an entry holds. A
`DirectiveSet` and a `VersionLimitSet` count as a change of their subject, which turns the directive
on or sets the limit. A subject with no change is as it was before there were any: no directive, no
version limit, and the house rule on.

`directive_standings`, `limit_standings`, and `house_rule_standings` give each subject's newest
change with how many it has had, which is the count whoever makes the next one numbers it from.

Each reader of the entries raises what the record raised, so a record that can't be read is never
read as no change. `switch_of` reads the record too, for a lane that acts under one house rule, and
gives `Unread` for it.
"""

from collections.abc import Sequence
from dataclasses import dataclass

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


@dataclass(frozen=True)
class Standing[E: MemberEntry]:
    """One subject's newest change, and how many changes it has had."""

    newest: E
    changes: int

    @property
    def in_force(self) -> bool:
        """Whether the newest change turns its subject on or sets it: a first entry always does."""
        match self.newest:
            case DirectiveChanged(on=on) | HouseRuleSwitched(on=on):
                return on
            case VersionLimitChanged(below=below):
                return below is not None
            case _:
                return True


def _standings[E: MemberEntry](
    entries: Sequence[MemberEntry], *kinds: type[E]
) -> dict[str, Standing[E]]:
    """The standing of each subject of `kinds`, by the subject."""
    found: dict[str, Standing[E]] = {}
    for entry in entries:
        if isinstance(entry, kinds):
            subject = _subject(entry)
            before = found[subject].changes if subject in found else 0
            found[subject] = Standing(entry, before + 1)
    return found


def _subject(entry: MemberEntry) -> str:
    """A first entry's name is its subject; a change's holds its number too."""
    return entry.subject if isinstance(entry, Change) else entry.name


def directive_standings(
    entries: Sequence[MemberEntry],
) -> dict[str, Standing[DirectiveSet | DirectiveChanged]]:
    """Each directive ever set or changed for the member, by its kind of change's name."""
    return _standings(entries, DirectiveSet, DirectiveChanged)


def limit_standings(
    entries: Sequence[MemberEntry],
) -> dict[str, Standing[VersionLimitSet | VersionLimitChanged]]:
    """Each version limit ever set or changed for the member, by its dependency's name."""
    return _standings(entries, VersionLimitSet, VersionLimitChanged)


def house_rule_standings(
    entries: Sequence[MemberEntry],
) -> dict[int, Standing[HouseRuleSwitched]]:
    """Each house rule ever switched for the member, by its number."""
    switches = _standings(entries, HouseRuleSwitched).values()
    return {switch.newest.rule: switch for switch in switches}


def directives_on(entries: Sequence[MemberEntry], member: Member) -> tuple[Directive, ...]:
    return tuple(
        standing.newest.directive(member)
        for standing in directive_standings(entries).values()
        if standing.in_force
    )


def limits_set(entries: Sequence[MemberEntry], member: Member) -> tuple[VersionLimit, ...]:
    limits = (standing.newest.limit(member) for standing in limit_standings(entries).values())
    return tuple(limit for limit in limits if limit is not None)


def rules_turned_off(entries: Sequence[MemberEntry]) -> tuple[int, ...]:
    """The numbers of the house rules turned off for the member."""
    switches = house_rule_standings(entries)
    return tuple(rule for rule, switch in switches.items() if not switch.in_force)


def switch_of(
    record: MemberRecord, member: MemberName, rule: int
) -> Standing[HouseRuleSwitched] | None | Unread:
    """The standing of house rule `rule`'s switch for the member, or None for a rule never switched,
    which is on. `Unread` says neither on nor off. Its reason names an error by its type, never its
    text, which can hold a row's."""
    try:
        return house_rule_standings(record.entries(member)).get(rule)
    except Exception as error:
        # Not swallowed: couldn't check, with its reason.
        why = type(error).__name__
        return Unread(f"whether house rule {rule} is on: {why} couldn't be checked")
