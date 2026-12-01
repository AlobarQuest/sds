"""Rule 11 at the "something happened" door: the entry it stores names who reported the fact."""

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import something_happened
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import Reported


@pytest.mark.parametrize("kind", ActorKind)
def test_rule_11_the_stored_entry_names_the_actor_who_reported_it(
    in_memory, portfolio, reported, kind
):
    by = Actor(kind, f"{kind.name.lower()}-1")
    answer = something_happened(in_memory, portfolio, reported(by=by))
    assert answer.taken is Taken.STORED
    [entry] = in_memory.entries(reported().member)
    assert type(entry) is Reported
    assert (entry.by.kind, entry.by.name) == (kind, by.name)


def test_rule_11_a_fact_that_names_no_actor_is_refused(in_memory, portfolio, reported):
    for by in (None, "a module", ActorKind.MODULE):
        answer = something_happened(in_memory, portfolio, reported(by=by))
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_WHOLE
    assert in_memory.entries(reported().member) == ()


def test_rule_11_the_same_fact_from_another_actor_is_a_conflict(in_memory, portfolio, reported):
    """Who reported it is part of the fact, so a second reporter can't take it over."""
    assert something_happened(in_memory, portfolio, reported()).taken is Taken.STORED
    other = Actor(ActorKind.INSTANCE, "instance-1")
    answer = something_happened(in_memory, portfolio, reported(by=other))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.A_CONFLICT
    [entry] = in_memory.entries(reported().member)
    assert entry.by == reported().by
