"""The read of what's in force, checked against its closed form, as the caller's own frozen values
(rule 30): each onboarded member's directives, version limits, and switched-off house rules, as
`sds.instance.web.record_reply.parts_reply` states them.

Every object is checked to have exactly its keys, each of its type (`reading.in_form`), and nothing
is named twice: no member, no directive, no version limit, and no house rule. A count of changes is
at least 0 and under `MOST_CHANGES`, and what's on or was ever set has had at least one. Anything
else is `NotItsForm`, naming where and never a value.

A member the instance couldn't read has no parts, `None`, which is never the same as having
nothing set.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from types import NoneType
from typing import Any, Final

from sds.change_manager.reading import Form, NotItsForm, in_form
from sds.instance.web.wire import (
    BELOW,
    CHANGES,
    DIRECTIVE,
    DIRECTIVES,
    HOUSE_RULES_OFF,
    MEMBER,
    MEMBERS,
    MOST_CHANGES,
    ON,
    ON_OFFER,
    PARTS,
    VERSION_LIMIT,
    VERSION_LIMITS,
)

MEMBERS_FORM: Final[Form] = {MEMBERS: (list,)}
MEMBER_FORM: Final[Form] = {MEMBER: (str,), PARTS: (dict, NoneType)}
PARTS_FORM: Final[Form] = {DIRECTIVES: (list,), VERSION_LIMITS: (list,), HOUSE_RULES_OFF: (list,)}
DIRECTIVE_FORM: Final[Form] = {DIRECTIVE: (str,), ON: (bool,), CHANGES: (int,), ON_OFFER: (bool,)}
VERSION_LIMIT_FORM: Final[Form] = {
    VERSION_LIMIT: (str,),
    BELOW: (str, NoneType),
    CHANGES: (int,),
}


@dataclass(frozen=True, kw_only=True)
class DirectiveInForce:
    """A directive by its kind of change's name: whether it's on, how many changes it has had, and
    whether the client may turn it on."""

    directive: str
    on: bool
    changes: int
    on_offer: bool


@dataclass(frozen=True, kw_only=True)
class LimitInForce:
    """A version limit by its dependency: the version to stay below, or None for a removed one, and
    how many changes it has had."""

    version_limit: str
    below: str | None
    changes: int


@dataclass(frozen=True, kw_only=True)
class Parts:
    """`house_rules_off` are the numbers of the house rules switched off for the member."""

    directives: tuple[DirectiveInForce, ...]
    version_limits: tuple[LimitInForce, ...]
    house_rules_off: tuple[int, ...]


@dataclass(frozen=True, kw_only=True)
class MemberParts:
    """`parts` is None for a member the instance couldn't read."""

    member: str
    parts: Parts | None


def members_parts_of(reply: object) -> tuple[MemberParts, ...]:
    """Each member with its parts. Raises `NotItsForm` for a reply that isn't in its closed form."""
    members = tuple(_member(given) for given in in_form(reply, MEMBERS_FORM, "the reply")[MEMBERS])
    _once("a member", (each.member for each in members))
    return members


def _member(given: object) -> MemberParts:
    fields = in_form(given, MEMBER_FORM, "a member")
    parts = fields[PARTS]
    return MemberParts(member=fields[MEMBER], parts=None if parts is None else _parts(parts))


def _parts(given: object) -> Parts:
    fields = in_form(given, PARTS_FORM, "a member's parts")
    directives = tuple(_directive(each) for each in fields[DIRECTIVES])
    limits = tuple(_limit(each) for each in fields[VERSION_LIMITS])
    rules = tuple(fields[HOUSE_RULES_OFF])
    if any(type(rule) is not int for rule in rules):
        raise NotItsForm("a house rule that's off isn't a number")
    _once("a directive", (each.directive for each in directives))
    _once("a version limit", (each.version_limit for each in limits))
    _once("a house rule", rules)
    return Parts(directives=directives, version_limits=limits, house_rules_off=rules)


def _directive(given: object) -> DirectiveInForce:
    fields = in_form(given, DIRECTIVE_FORM, "a directive")
    _check_count(fields, "a directive", fewest=1 if fields[ON] else 0)
    return DirectiveInForce(**fields)


def _limit(given: object) -> LimitInForce:
    fields = in_form(given, VERSION_LIMIT_FORM, "a version limit")
    _check_count(fields, "a version limit", fewest=1)
    return LimitInForce(**fields)


def _check_count(fields: dict[str, Any], what: str, *, fewest: int) -> None:
    if not fewest <= fields[CHANGES] < MOST_CHANGES:
        raise NotItsForm(f"{what}'s {CHANGES} can't be its count")


def _once(what: str, names: Iterable[object]) -> None:
    held = list(names)
    if len(set(held)) != len(held):
        raise NotItsForm(f"{what} is given twice")
