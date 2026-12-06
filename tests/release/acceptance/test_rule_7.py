"""Rule 7, the add-an-acceptance path's part: only the client accepts the client's work. A login
that names any other kind of actor adds nothing (D-132)."""

import pytest

from sds.intake.answers import Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Accepted, NotAccepted
from sds.release.add_an_acceptance import Acceptance, add_an_acceptance
from tests.release.acceptance.conftest import Names

OTHERS = [kind for kind in ActorKind if kind is not ActorKind.PERSON_AT_THE_CLIENT]


@pytest.mark.parametrize("answer", Acceptance)
@pytest.mark.parametrize("kind", OTHERS)
def test_rule_7_a_login_that_names_any_other_actor_adds_nothing(waiting, arrival, kind, answer):
    found = add_an_acceptance(waiting.record, Names(Actor(kind, "someone")), arrival(answer=answer))
    assert found.taken is not Taken.STORED
    assert waiting.of(Accepted) + waiting.of(NotAccepted) == []
