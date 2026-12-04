"""Rule 22 at the "something happened" door: a fact that can start work is reported by a module,
and its kind of change is what its kind's rule gives, which code declares. A model never reports
one, and neither does a person."""

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import facts_work
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Happened
from sds.record.member_entries import Reported
from tests.intake.conftest import happened


@pytest.mark.parametrize("kind", sorted(set(ActorKind) - {ActorKind.MODULE}, key=str))
def test_rule_22_a_fact_with_a_kind_by_anyone_but_a_module_is_refused(
    spy, work_spy, portfolio, of_a_kind, kind
):
    answer = happened(spy, portfolio, of_a_kind(by=Actor(kind, "someone")), work_spy)
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_BY_A_MODULE
    assert (spy.calls, work_spy.calls) == ([], [])


def test_rule_22_a_fact_with_a_kind_by_a_module_is_kept(
    in_memory, work_record, portfolio, of_a_kind
):
    fact = of_a_kind()
    assert happened(in_memory, portfolio, fact, work_record).taken is Taken.STORED
    [entry] = in_memory.entries(fact.member)
    assert (entry.kind, entry.by) == (fact.kind, fact.by)


@pytest.mark.parametrize("kind", sorted(set(ActorKind) - {ActorKind.MODULE}, key=str))
def test_rule_22_the_record_itself_refuses_a_fact_with_a_kind_not_by_a_module(of_a_kind, kind):
    fact = of_a_kind()
    with pytest.raises(ValueError, match="by a module"):
        Reported(**(vars(fact) | {"by": Actor(kind, "someone")}))


def test_rule_22_the_works_kind_of_change_is_the_one_the_rule_gives(
    in_memory, work_record, portfolio, of_a_kind
):
    fact = of_a_kind()
    happened(in_memory, portfolio, fact, work_record)
    [first] = work_record.entries(facts_work(fact.member, fact.fact))
    assert type(first) is Happened
    assert first.kind == "made-up change"
