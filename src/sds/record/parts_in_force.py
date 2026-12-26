"""Each onboarded member's directives, version limits, and switched-off house rules, as the
instance's reads show them to the client and to the Warden (rules 7 and 8).

`parts_shown` gives each of the client's members whose onboarding is in force, in their names'
order. It gives every directive and version limit its record holds, a removed one included, with how
many changes its subject has had (`sds.record.changes_in_force`), and each kind of change that's on
offer (`DIRECTIVES_ON_OFFER`), also when the client never set it. A house rule is off here only by
the Warden's switch in the member's record; an instance's setting that turns one off isn't read.

A member whose record can't be read is `UnreadParts`, never one with nothing set, since whether it's
onboarded isn't known either. A list of members that can't be read raises. It only reads.
"""

from dataclasses import dataclass

from sds.members_and_directives.kinds_of_change import DIRECTIVES_ON_OFFER
from sds.record.changes_in_force import directive_standings, limit_standings, rules_turned_off
from sds.record.onboarding_in_force import in_force
from sds.record.onboardings import Onboardings


@dataclass(frozen=True, kw_only=True)
class ShownDirective:
    kind: str
    on: bool
    changes: int
    on_offer: bool


@dataclass(frozen=True, kw_only=True)
class ShownLimit:
    """`below` is None for a limit that was removed."""

    dependency: str
    below: str | None
    changes: int


@dataclass(frozen=True, kw_only=True)
class ShownParts:
    """`rules_off` are the numbers of the house rules the Warden switched off for the member."""

    member: str
    directives: tuple[ShownDirective, ...]
    limits: tuple[ShownLimit, ...]
    rules_off: tuple[int, ...]


@dataclass(frozen=True, kw_only=True)
class UnreadParts:
    """A member whose record couldn't be read, and the error's type: never its text, which can hold
    a row's."""

    member: str
    error: str


def parts_shown(onboardings: Onboardings) -> tuple[ShownParts | UnreadParts, ...]:
    listed = onboardings.listed.members(onboardings.client)
    each = (_parts_of(onboardings, member.name) for member in listed)
    return tuple(parts for parts in each if parts is not None)


def _parts_of(onboardings: Onboardings, member: str) -> ShownParts | UnreadParts | None:
    """None for a member that isn't onboarded."""
    try:
        entries = onboardings.entries(member)
        if in_force(entries) is None:
            return None
        directives, limits = directive_standings(entries), limit_standings(entries)
        rules_off = rules_turned_off(entries)
    except Exception as error:
        # Not swallowed: the member is given as unread, and the read's log line names the type.
        return UnreadParts(member=member, error=type(error).__name__)
    offered = [kind.name for kind in DIRECTIVES_ON_OFFER]
    shown = []
    for kind in dict.fromkeys([*offered, *sorted(directives)]):
        standing = directives.get(kind)
        shown.append(
            ShownDirective(
                kind=kind,
                on=standing is not None and standing.in_force,
                changes=0 if standing is None else standing.changes,
                on_offer=kind in offered,
            )
        )
    return ShownParts(
        member=member,
        directives=tuple(shown),
        limits=tuple(
            ShownLimit(dependency=name, below=standing.newest.below, changes=standing.changes)
            for name, standing in sorted(limits.items())
        ),
        rules_off=tuple(sorted(rules_off)),
    )
