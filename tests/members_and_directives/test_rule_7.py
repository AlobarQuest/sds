"""Rule 7, this area's part: a client's directives cover only that client's members."""

from dataclasses import replace

import pytest

from sds.members_and_directives.coverage import Coverage, what_covers
from sds.members_and_directives.directives import Directive
from sds.members_and_directives.house_rules import TurnedOff
from sds.members_and_directives.people import Member, Portfolio


def test_rule_7_another_clients_directive_never_covers(
    member, other_member, routine_update, nothing_known, kinds
):
    theirs = Directive(other_member, "test routine update", kinds)
    answer = what_covers(member, routine_update, replace(nothing_known, directives=(theirs,)))
    assert answer.answer is Coverage.COULDNT_CHECK
    assert "another member" in answer.reason


def test_rule_7_a_directive_for_another_member_of_the_same_client_never_covers(
    member, client, routine_update, nothing_known, kinds
):
    sibling = Directive(Member("app-c", client), "test routine update", kinds)
    answer = what_covers(member, routine_update, replace(nothing_known, directives=(sibling,)))
    assert answer.answer is Coverage.COULDNT_CHECK


def test_rule_7_another_members_switch_never_turns_off_a_house_rule_here(
    member, other_member, nothing_known, routine_update
):
    known = replace(nothing_known, turned_off=(TurnedOff(other_member, 4),))
    assert what_covers(member, routine_update, known).answer is Coverage.COULDNT_CHECK


def test_rule_7_another_clients_member_is_never_in_a_portfolio(client, member, other_member):
    with pytest.raises(ValueError, match="app-b"):
        Portfolio(client, [member, other_member])


def test_rule_7_a_portfolio_holds_its_clients_members(client, member):
    sibling = Member("app-c", client)
    assert Portfolio(client, [member, sibling]).members == frozenset({member, sibling})
