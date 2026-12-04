"""Rule 34: Make can't change what Verify checks. What Make made holds the candidate and nothing
that picks or tunes a check, and a model can't write it."""

from dataclasses import fields
from datetime import UTC, datetime

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Made
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind

MODULE = Actor(ActorKind.MODULE, "module-1")
CANDIDATE = Candidate(statement=((ItemKind.DATABASE, "app"),))
AT = datetime(2026, 1, 1, tzinfo=UTC)


def names(kind: type) -> list[str]:
    return [field.name for field in fields(kind)]


def test_rule_34_it_holds_the_candidate_and_nothing_more():
    assert names(Made) == [*names(Entry), "candidate"]


def test_rule_34_the_candidate_holds_its_commit_base_and_statement_and_nothing_more():
    assert names(Candidate) == ["commit", "base", "statement"]


def test_rule_34_a_model_cant_write_it():
    assert ActorKind.MODEL not in Made.by_whom


@pytest.mark.parametrize("candidate", [None, CANDIDATE.content(), CANDIDATE.statement])
def test_rule_34_it_holds_a_candidate_and_nothing_in_its_place(candidate):
    with pytest.raises(ValueError, match="holds a candidate"):
        Made(work="work-1", stage=Stage.MAKE, round=1, by=MODULE, at=AT, candidate=candidate)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.MAKE])
def test_rule_34_it_is_written_at_make_and_at_no_other_stage(stage):
    with pytest.raises(ValueError, match="written at Make"):
        Made(work="work-1", stage=stage, round=1, by=MODULE, at=AT, candidate=CANDIDATE)
