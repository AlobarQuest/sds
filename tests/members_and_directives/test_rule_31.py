"""Rule 31, this area's part: a covered answer names the directive or house rule that covers it.

The record can then say the approval is a machine's, from applying that directive or house rule.
"""

from dataclasses import replace

import pytest

from sds.members_and_directives.coverage import Coverage, WhatCovers, what_covers
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS, SECURITY_PATCH


def test_rule_31_a_directive_that_covers_is_named(member, routine_update, nothing_known, directive):
    known = replace(nothing_known, directives=(directive,))
    assert what_covers(member, routine_update, known).by == (directive,)


def test_rule_31_a_house_rule_that_covers_is_named_by_its_number(member, restart, nothing_known):
    kinds = {rule.number: frozenset({restart} if rule.number == 4 else ()) for rule in HOUSE_RULES}
    answer = what_covers(member, restart, replace(nothing_known, house_rule_kinds=kinds))
    assert answer.by == (HOUSE_RULES[3],)
    assert HOUSE_RULES[3].number == 4


def test_rule_31_a_security_patch_is_covered_by_house_rule_7_named_and_no_directive(
    member, nothing_known
):
    known = replace(nothing_known, house_rule_kinds=HOUSE_RULE_KINDS)
    assert what_covers(member, SECURITY_PATCH, known).by == (HOUSE_RULES[6],)
    assert HOUSE_RULES[6].number == 7


def test_rule_31_everything_that_covers_is_named_directives_first(
    member, routine_update, nothing_known, directive
):
    kinds = {rule.number: frozenset({routine_update}) for rule in HOUSE_RULES}
    known = replace(nothing_known, directives=(directive,), house_rule_kinds=kinds)
    assert what_covers(member, routine_update, known).by == (directive, *HOUSE_RULES)


def test_rule_31_covered_without_naming_what_covers_is_refused():
    with pytest.raises(ValueError, match="names what covers"):
        WhatCovers(Coverage.COVERED)


@pytest.mark.parametrize("answer", [Coverage.NOT_COVERED, Coverage.COULDNT_CHECK])
def test_rule_31_only_covered_names_a_directive_or_house_rule(answer):
    with pytest.raises(ValueError, match="names nothing"):
        WhatCovers(answer, by=(HOUSE_RULES[0],), reason="a reason")


@pytest.mark.parametrize("by", [("house rule 1",), (None,)])
def test_rule_31_only_a_directive_or_a_house_rule_covers(by):
    with pytest.raises(ValueError, match="directive or a house rule"):
        WhatCovers(Coverage.COVERED, by=by)
