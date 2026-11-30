"""Rule 8, this area's part: seven house rules, for every member, and which can be turned off."""

from dataclasses import replace

import pytest

from sds.members_and_directives.coverage import Coverage, what_covers
from sds.members_and_directives.house_rules import HOUSE_RULES, TurnedOff


def test_rule_8_there_are_seven_house_rules_each_with_its_text():
    assert [rule.number for rule in HOUSE_RULES] == [1, 2, 3, 4, 5, 6, 7]
    assert all(rule.text.strip() for rule in HOUSE_RULES)


def test_rule_8_only_house_rules_4_and_5_can_be_turned_off():
    assert [rule.number for rule in HOUSE_RULES if rule.can_be_turned_off] == [4, 5]


@pytest.mark.parametrize("number", [1, 2, 3, 6, 7])
def test_rule_8_turning_off_any_other_house_rule_is_refused(member, number):
    with pytest.raises(ValueError, match=f"house rule {number} can't be turned off"):
        TurnedOff(member, number)


@pytest.mark.parametrize("number", [0, 8, -1, True, "4", 4.0, None])
def test_rule_8_turning_off_what_is_not_a_house_rule_is_refused(member, number):
    with pytest.raises(ValueError, match="isn't a house rule"):
        TurnedOff(member, number)


@pytest.mark.parametrize("number", [4, 5])
def test_rule_8_house_rules_4_and_5_can_be_turned_off_for_a_member(member, number):
    assert TurnedOff(member, number).number == number


def test_rule_8_a_house_rule_covers_every_member_with_no_directive(
    member, other_member, restart, nothing_known
):
    kinds = {rule.number: frozenset({restart} if rule.number == 4 else ()) for rule in HOUSE_RULES}
    known = replace(nothing_known, house_rule_kinds=kinds)
    for each in (member, other_member):
        assert what_covers(each, restart, known).answer is Coverage.COVERED
