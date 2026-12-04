"""Rule 11: the record names who acted. What Make made is a module's, and no one else's."""

from datetime import UTC, datetime

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Made
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind

CANDIDATE = Candidate(statement=((ItemKind.SETTING, "PAGE_SIZE"),))
AT = datetime(2026, 1, 1, tzinfo=UTC)


def made(by: Actor) -> Made:
    return Made(work="work-1", stage=Stage.MAKE, round=1, by=by, at=AT, candidate=CANDIDATE)


def test_rule_11_a_module_is_its_actor_and_is_named():
    module = Actor(ActorKind.MODULE, "module-1")
    assert made(module).by == module
    assert Made.by_whom == {ActorKind.MODULE}


@pytest.mark.parametrize(
    "kind",
    [ActorKind.MODEL, ActorKind.WARDEN, ActorKind.PERSON_AT_THE_CLIENT, ActorKind.INSTANCE],
)
def test_rule_11_anyone_else_is_refused_as_its_actor(kind):
    with pytest.raises(ValueError, match=f"^Made can't be by {kind.value}$"):
        made(Actor(kind, "x"))


def test_rule_11_every_kind_of_actor_but_a_module_is_refused():
    assert set(ActorKind) - Made.by_whom == {
        ActorKind.MODEL,
        ActorKind.WARDEN,
        ActorKind.PERSON_AT_THE_CLIENT,
        ActorKind.INSTANCE,
    }
