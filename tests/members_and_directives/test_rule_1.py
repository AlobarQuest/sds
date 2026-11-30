"""Rule 1, this area's part: nothing covers an act unless a directive names its kind exactly."""

from dataclasses import replace

from sds.members_and_directives.coverage import Coverage, what_covers
from sds.members_and_directives.directives import Directive, KindOfChange


def test_rule_1_an_act_nothing_covers_is_not_covered(member, routine_update, nothing_known):
    assert what_covers(member, routine_update, nothing_known).answer is Coverage.NOT_COVERED


def test_rule_1_a_directive_that_names_the_kind_covers_it(
    member, routine_update, nothing_known, directive
):
    known = replace(nothing_known, directives=(directive,))
    assert what_covers(member, routine_update, known).answer is Coverage.COVERED


def test_rule_1_a_directive_covers_no_kind_it_does_not_name(
    member, restart, nothing_known, directive
):
    known = replace(nothing_known, directives=(directive,))
    assert what_covers(member, restart, known).answer is Coverage.NOT_COVERED


def test_rule_1_a_directive_covers_only_its_exact_name(member, kinds, nothing_known):
    """How far a directive reaches isn't settled, so a near name covers nothing."""
    directive = Directive(member, "test routine update", kinds)
    known = replace(nothing_known, directives=(directive,))
    for near in ["test routine", "Test Routine Update", "test routine update ", "routine update"]:
        assert what_covers(member, KindOfChange(near), known).answer is Coverage.NOT_COVERED
