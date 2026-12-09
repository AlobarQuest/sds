"""Propose checks a dependency update against the member's version limits before it keeps the
proposal version of work a fact started (D-137, D-138). Under every limit that applies, the
version is kept as before."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed
from sds.propose.dependency import Dependency
from sds.record.member_entries import MemberName
from tests.orchestrator.propose.fact.conftest import (
    CLIENT,
    MEMBER,
    NAME,
    NEW,
    OLD,
    LimitsReader,
    below,
    with_dependency,
)

UNDER = {
    "no limits": (),
    "under the limit": (below("8.0.1"),),
    "a limit for another dependency": (below("8.0.0", dependency="another-dep"),),
    "under each of two limits": (below("9.0.0"), below("8.1.0")),
}


@pytest.mark.parametrize("limits", UNDER.values(), ids=UNDER)
def test_a_version_under_every_limit_is_kept_as_before(fact_flow, limits):
    with_dependency(fact_flow)
    fact_flow.version_limits = LimitsReader(*limits)
    assert fact_flow.step().kind is StepKind.RAN
    [proposed] = fact_flow.of(Proposed)
    assert proposed.version.dependency == Dependency(name=NAME, old=OLD, new=NEW)


def test_the_limits_read_are_the_work_s_member_s(fact_flow):
    with_dependency(fact_flow)
    fact_flow.step()
    assert fact_flow.version_limits.read == [MemberName(client=CLIENT, name=MEMBER)]


def test_a_kind_with_no_dependency_never_reads_the_limits(fact_flow):
    fact_flow.version_limits = LimitsReader(below("0.0.1", dependency="fastjson"))
    assert fact_flow.step().kind is StepKind.RAN
    assert fact_flow.version_limits.read == []
    assert len(fact_flow.of(Proposed)) == 1
