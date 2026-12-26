"""The read of what's in force, checked against its closed form, as the caller's own frozen values
(rule 30): each onboarded member's directives, version limits, and switched-off house rules, as
`sds.instance.web.record_reply.parts_reply` states them. The Warden's read gives each house rule
that can be switched in place of the numbers of those that are off, so each has its own form
(`members_parts_of`, `wardens_parts_of`).

Every object is checked to have exactly its keys, each of its type (`reading.in_form`), and nothing
is named twice: no member, no directive, no version limit, and no house rule. A count of changes is
at least 0 and under `MOST_CHANGES`, and what's on or was ever set has had at least one. The
Warden's house rules are exactly those that can be switched. One that was switched has its newest
switch's time, with its zone, and reason, and one never switched is on, with neither. Anything else
is `NotItsForm`, naming where and never a value.

A member the instance couldn't read has no parts, `None`, which is never the same as having
nothing set.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from types import NoneType
from typing import Any, Final

from sds.change_manager.reading import Form, NotItsForm, in_form
from sds.instance.web.wire import (
    AT,
    BELOW,
    CHANGES,
    DIRECTIVE,
    DIRECTIVES,
    HOUSE_RULE,
    HOUSE_RULES,
    HOUSE_RULES_OFF,
    MEMBER,
    MEMBERS,
    MOST_CHANGES,
    ON,
    ON_OFFER,
    PARTS,
    REASON,
    VERSION_LIMIT,
    VERSION_LIMITS,
)
from sds.members_and_directives.house_rules import CAN_BE_TURNED_OFF

MEMBERS_FORM: Final[Form] = {MEMBERS: (list,)}
MEMBER_FORM: Final[Form] = {MEMBER: (str,), PARTS: (dict, NoneType)}
PARTS_FORM: Final[Form] = {DIRECTIVES: (list,), VERSION_LIMITS: (list,), HOUSE_RULES_OFF: (list,)}
WARDENS_PARTS_FORM: Final[Form] = {
    DIRECTIVES: (list,),
    VERSION_LIMITS: (list,),
    HOUSE_RULES: (list,),
}
HOUSE_RULE_FORM: Final[Form] = {
    HOUSE_RULE: (int,),
    ON: (bool,),
    CHANGES: (int,),
    AT: (str, NoneType),
    REASON: (str, NoneType),
}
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
class HouseRuleInForce:
    """A house rule by its number: whether it's on in the member's record, how many switches it has
    had, and the newest one's time and reason, or None for one never switched."""

    house_rule: int
    on: bool
    changes: int
    at: str | None
    reason: str | None


@dataclass(frozen=True, kw_only=True)
class Parts:
    """`house_rules_off` are the numbers of the house rules switched off for the member.
    `house_rules` are those that can be switched, which only the Warden's read gives."""

    directives: tuple[DirectiveInForce, ...]
    version_limits: tuple[LimitInForce, ...]
    house_rules_off: tuple[int, ...]
    house_rules: tuple[HouseRuleInForce, ...] = ()


@dataclass(frozen=True, kw_only=True)
class MemberParts:
    """`parts` is None for a member the instance couldn't read."""

    member: str
    parts: Parts | None


def members_parts_of(reply: object) -> tuple[MemberParts, ...]:
    """Each member with its parts, from the client's read. Raises `NotItsForm` for a reply that
    isn't in its closed form."""
    return _members(reply, _clients_parts)


def wardens_parts_of(reply: object) -> tuple[MemberParts, ...]:
    """The same, from the Warden's read."""
    return _members(reply, _wardens_parts)


def _members(reply: object, parts_of: Callable[[object], Parts]) -> tuple[MemberParts, ...]:
    given = in_form(reply, MEMBERS_FORM, "the reply")[MEMBERS]
    members = tuple(_member(each, parts_of) for each in given)
    _once("a member", (each.member for each in members))
    return members


def _member(given: object, parts_of: Callable[[object], Parts]) -> MemberParts:
    fields = in_form(given, MEMBER_FORM, "a member")
    parts = fields[PARTS]
    return MemberParts(member=fields[MEMBER], parts=None if parts is None else parts_of(parts))


def _clients_parts(given: object) -> Parts:
    fields = in_form(given, PARTS_FORM, "a member's parts")
    rules = tuple(fields[HOUSE_RULES_OFF])
    if any(type(rule) is not int for rule in rules):
        raise NotItsForm("a house rule that's off isn't a number")
    _once("a house rule", rules)
    return _parts(fields, rules, ())


def _wardens_parts(given: object) -> Parts:
    fields = in_form(given, WARDENS_PARTS_FORM, "a member's parts")
    rules = tuple(_house_rule(each) for each in fields[HOUSE_RULES])
    if sorted(each.house_rule for each in rules) != sorted(CAN_BE_TURNED_OFF):
        raise NotItsForm("the house rules aren't those that can be switched, each once")
    return _parts(fields, tuple(each.house_rule for each in rules if not each.on), rules)


def _parts(
    fields: dict[str, Any], rules_off: tuple[int, ...], rules: tuple[HouseRuleInForce, ...]
) -> Parts:
    directives = tuple(_directive(each) for each in fields[DIRECTIVES])
    limits = tuple(_limit(each) for each in fields[VERSION_LIMITS])
    _once("a directive", (each.directive for each in directives))
    _once("a version limit", (each.version_limit for each in limits))
    return Parts(
        directives=directives,
        version_limits=limits,
        house_rules_off=rules_off,
        house_rules=rules,
    )


def _house_rule(given: object) -> HouseRuleInForce:
    fields = in_form(given, HOUSE_RULE_FORM, "a house rule")
    _check_count(fields, "a house rule", fewest=0 if fields[ON] else 1)
    never = fields[CHANGES] == 0
    if (fields[AT] is None) is not never or (fields[REASON] is None) is not never:
        raise NotItsForm("a house rule has its newest switch's time and reason once it's switched")
    if not never and not _is_a_time(fields[AT]):
        raise NotItsForm(f"a house rule's {AT} isn't a time with its zone")
    return HouseRuleInForce(**fields)


def _is_a_time(text: str) -> bool:
    try:
        return datetime.fromisoformat(text).tzinfo is not None
    except ValueError:
        # Not swallowed: the reply isn't in its form, which the caller says.
        return False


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
