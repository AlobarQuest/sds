"""Rule 22: nothing a model returns decides, merges, deploys, or verifies. What Release does is what
Make's entry states, so a model never writes that entry."""

from datetime import UTC, datetime

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Made
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind


def test_rule_22_a_made_by_a_model_cant_be_built():
    with pytest.raises(ValueError, match="^Made can't be by a model$"):
        Made(
            work="work-1",
            stage=Stage.MAKE,
            round=1,
            by=Actor(ActorKind.MODEL, "model-1"),
            at=datetime(2026, 1, 1, tzinfo=UTC),
            candidate=Candidate(statement=((ItemKind.DATABASE, "app"),)),
        )
