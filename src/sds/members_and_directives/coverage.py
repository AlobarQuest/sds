"""What covers an act: a directive, a house rule, nothing, or it couldn't be checked."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import NoReturn

from sds.members_and_directives.directives import Directive, KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES, HouseRule, TurnedOff
from sds.members_and_directives.people import Member

COLLECTIONS = (tuple, list, set, frozenset)


class Coverage(Enum):
    COVERED = "covered"
    NOT_COVERED = "not covered"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("coverage is one of three; compare it with `is`")


@dataclass(frozen=True)
class WhatCovers:
    """Covered names each directive and house rule that covers. The other two give a reason. Not
    covered also names each house rule that would cover the act if it weren't turned off for the
    member."""

    answer: Coverage
    by: tuple[Directive | HouseRule, ...] = ()
    reason: str = ""
    turned_off: tuple[HouseRule, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Coverage):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if not all(isinstance(each, Directive | HouseRule) for each in self.by):
            raise ValueError("only a directive or a house rule covers an act")
        if self.answer is Coverage.COVERED and (not self.by or self.reason):
            raise ValueError("covered names what covers, and gives no reason")
        if self.answer is not Coverage.COVERED and (self.by or not self.reason.strip()):
            raise ValueError(f"{self.answer.value} names nothing, and gives a reason")
        if self.turned_off and self.answer is not Coverage.NOT_COVERED:
            raise ValueError("only not covered names a house rule that's turned off")

    def __bool__(self) -> NoReturn:
        raise TypeError("an answer has three values; compare its `answer` with `is`")


@dataclass(frozen=True)
class Unread:
    """A part of what's known that couldn't be read whole. The reason is shown: it holds no secret.

    A part read only in part is unread, never a shorter list.
    """

    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("an unread part says why it couldn't be read")


@dataclass(frozen=True)
class Known:
    """What's known of one member. Each part is read whole, or `Unread`.

    `house_rule_kinds` gives, for each house rule's number, the kinds of change it covers. A
    directive or a house rule turned off for any other member means the part was read wrong, so
    the answer is couldn't check, even where this member's own directive would cover the act.
    """

    directives: object
    house_rule_kinds: object
    turned_off: object


class _CantRead(Exception):
    """A part of what's known isn't read whole, or isn't the shape of what's known."""


def what_covers(member: Member, kind: KindOfChange, known: Known) -> WhatCovers:
    if not isinstance(member, Member) or not isinstance(kind, KindOfChange):
        raise TypeError("what covers an act takes a member and a kind of change")
    if not isinstance(known, Known):
        raise TypeError("what covers an act takes what's known of the member")
    try:
        directives = _directives(member, known.directives)
        kinds = _house_rule_kinds(known.house_rule_kinds)
        turned_off = _turned_off(member, known.turned_off)
    except _CantRead as error:
        # Not swallowed: the answer is couldn't check, and its reason is the error's.
        return WhatCovers(Coverage.COULDNT_CHECK, reason=str(error))
    rules = [rule for rule in HOUSE_RULES if kind in kinds[rule.number]]
    by = tuple(dict.fromkeys(d for d in directives if d.kind == kind)) + tuple(
        rule for rule in rules if rule.number not in turned_off
    )
    if by:
        return WhatCovers(Coverage.COVERED, by=by)
    reason = f"no directive or house rule covers {kind.name!r} for {member.name}"
    return WhatCovers(Coverage.NOT_COVERED, reason=reason, turned_off=tuple(rules))


def _directives(member: Member, part: object) -> tuple[Directive, ...]:
    if isinstance(part, Unread):
        raise _CantRead(f"the directives can't be read: {part.reason}")
    if not isinstance(part, COLLECTIONS):
        raise _CantRead(f"the directives are a {type(part).__name__}, not a list")
    for each in part:
        if not isinstance(each, Directive):
            raise _CantRead(f"the directives hold a {type(each).__name__}, not a directive")
        if each.member != member:
            raise _CantRead("the directives hold one for another member")
    return tuple(part)


def _house_rule_kinds(part: object) -> Mapping[int, frozenset[KindOfChange]]:
    if isinstance(part, Unread):
        raise _CantRead(f"the house rules' kinds of change can't be read: {part.reason}")
    if not isinstance(part, Mapping):
        given = type(part).__name__
        raise _CantRead(f"the house rules' kinds of change are a {given}, not a mapping")
    numbers = [rule.number for rule in HOUSE_RULES]
    if any(type(key) is not int or key not in numbers for key in part):
        raise _CantRead("the house rules' kinds of change are given for what isn't a house rule")
    if missing := [number for number in numbers if number not in part]:
        raise _CantRead(f"the kinds of change for house rule {missing[0]} are missing")
    kinds: dict[int, frozenset[KindOfChange]] = {}
    for number, given in part.items():
        if not isinstance(given, COLLECTIONS) or not all(
            isinstance(each, KindOfChange) for each in given
        ):
            raise _CantRead(f"the kinds of change for house rule {number} aren't kinds of change")
        kinds[number] = frozenset(given)
    return kinds


def _turned_off(member: Member, part: object) -> frozenset[int]:
    if isinstance(part, Unread):
        raise _CantRead(f"the house rules turned off can't be read: {part.reason}")
    if not isinstance(part, COLLECTIONS):
        raise _CantRead(f"the house rules turned off are a {type(part).__name__}, not a list")
    for each in part:
        if not isinstance(each, TurnedOff):
            raise _CantRead(f"the house rules turned off hold a {type(each).__name__}")
        if each.member != member:
            raise _CantRead("the house rules turned off hold one for another member")
    return frozenset(each.number for each in part)
