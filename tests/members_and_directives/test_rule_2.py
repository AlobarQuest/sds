"""Rule 2, this area's part: an act is covered by a directive or a house rule, or it isn't."""

from dataclasses import replace

import pytest

from sds.members_and_directives.coverage import Coverage, Known, Unread, what_covers
from sds.members_and_directives.grants import Grant
from sds.members_and_directives.house_rules import HOUSE_RULES, TurnedOff
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS, SECURITY_PATCH

ALL_READ = {rule.number: frozenset() for rule in HOUSE_RULES}


def kinds_with(number, kind):
    return {rule.number: frozenset({kind} if rule.number == number else ()) for rule in HOUSE_RULES}


def test_rule_2_not_covered_is_an_answer_with_a_reason(member, routine_update, nothing_known):
    answer = what_covers(member, routine_update, nothing_known)
    assert answer.answer is Coverage.NOT_COVERED
    assert "test routine update" in answer.reason


@pytest.mark.parametrize("rule", HOUSE_RULES, ids=lambda rule: f"house rule {rule.number}")
def test_rule_2_a_house_rule_covers_the_kinds_it_is_given(member, restart, nothing_known, rule):
    known = replace(nothing_known, house_rule_kinds=kinds_with(rule.number, restart))
    assert what_covers(member, restart, known).answer is Coverage.COVERED


@pytest.mark.parametrize("number", [4, 5])
def test_rule_2_a_house_rule_turned_off_covers_nothing(member, restart, nothing_known, number):
    known = replace(
        nothing_known,
        house_rule_kinds=kinds_with(number, restart),
        turned_off=(TurnedOff(member, number),),
    )
    assert what_covers(member, restart, known).answer is Coverage.NOT_COVERED


@pytest.mark.parametrize("directives", ["none", "only for another kind"])
def test_rule_2_house_rule_7_covers_a_security_patch_whatever_the_directives(
    member, nothing_known, directive, directives
):
    given = () if directives == "none" else (directive,)
    known = replace(nothing_known, directives=given, house_rule_kinds=HOUSE_RULE_KINDS)
    answer = what_covers(member, SECURITY_PATCH, known)
    assert answer.answer is Coverage.COVERED
    assert answer.by == (HOUSE_RULES[6],)


def test_rule_2_house_rule_7_cant_be_turned_off(member):
    with pytest.raises(ValueError, match="can't be turned off"):
        TurnedOff(member, 7)


def test_rule_2_a_grant_is_not_a_directive(member, routine_update, nothing_known, features):
    grant = Grant(member, "test uptime report", features)
    known = replace(nothing_known, directives=(grant,))
    answer = what_covers(member, routine_update, known)
    assert answer.answer is Coverage.COULDNT_CHECK
    assert "Grant" in answer.reason


@pytest.mark.parametrize("part", ["directives", "house_rule_kinds", "turned_off"])
def test_rule_2_a_part_that_cannot_be_read_gives_couldnt_check(
    member, routine_update, nothing_known, directive, part
):
    known = replace(nothing_known, directives=(directive,))
    known = replace(known, **{part: Unread("the store didn't answer")})
    answer = what_covers(member, routine_update, known)
    assert answer.answer is Coverage.COULDNT_CHECK
    assert "the store didn't answer" in answer.reason


@pytest.mark.parametrize("missing", [rule.number for rule in HOUSE_RULES])
def test_rule_2_a_shorter_list_of_house_rules_gives_couldnt_check(
    member, routine_update, nothing_known, missing
):
    kinds = {n: k for n, k in nothing_known.house_rule_kinds.items() if n != missing}
    answer = what_covers(member, routine_update, replace(nothing_known, house_rule_kinds=kinds))
    assert answer.answer is Coverage.COULDNT_CHECK
    assert f"house rule {missing}" in answer.reason


@pytest.mark.parametrize(
    "known",
    [
        Known(directives=None, house_rule_kinds=ALL_READ, turned_off=()),
        Known(directives="test routine update", house_rule_kinds=ALL_READ, turned_off=()),
        Known(directives=(), house_rule_kinds=None, turned_off=()),
        Known(directives=(), house_rule_kinds=ALL_READ | {8: frozenset()}, turned_off=()),
        Known(directives=(), house_rule_kinds=ALL_READ | {1: "test restart"}, turned_off=()),
        Known(directives=(), house_rule_kinds=ALL_READ | {1: {"test restart"}}, turned_off=()),
        Known(directives=(), house_rule_kinds=ALL_READ, turned_off=None),
        Known(directives=(), house_rule_kinds=ALL_READ, turned_off=(4,)),
    ],
)
def test_rule_2_what_is_not_the_shape_of_what_is_known_gives_couldnt_check(
    member, routine_update, known
):
    assert what_covers(member, routine_update, known).answer is Coverage.COULDNT_CHECK


def test_rule_2_couldnt_check_is_never_read_as_covered_or_not(member, routine_update):
    answer = what_covers(member, routine_update, Known(Unread("x"), Unread("y"), Unread("z")))
    with pytest.raises(TypeError):
        bool(answer.answer)
    with pytest.raises(TypeError):
        bool(answer)


@pytest.mark.parametrize("reason", ["", " ", None])
def test_rule_2_an_unread_part_says_why(reason):
    with pytest.raises(ValueError, match="why"):
        Unread(reason)
