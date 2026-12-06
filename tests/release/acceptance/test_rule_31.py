"""Rules 7, 11, and 31, the add-an-acceptance path's part: an acceptance is a person at the
client's, tied to their proven login, and the record names the person the login checker names. No
other kind of actor's answer can come from this path."""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import STORED, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Accepted, NotAccepted
from sds.release.add_an_acceptance import Acceptance, add_an_acceptance
from tests.decide.conftest import WHO_ANSWERED


class Names:
    def __init__(self, actor):
        self.actor = actor

    def check(self, _token):
        return TokenAnswer(Checked.WHO_IT_IS, actor=self.actor)


@pytest.mark.parametrize("answer", Acceptance)
def test_rule_31_the_answer_names_the_person_the_checker_names(waiting, accept, answer):
    assert accept(answer=answer) == STORED
    [entry] = waiting.of(Accepted) + waiting.of(NotAccepted)
    assert entry.by == WHO_ANSWERED
    assert entry.by.kind is ActorKind.PERSON_AT_THE_CLIENT


@pytest.mark.parametrize(
    "kind", [kind for kind in ActorKind if kind is not ActorKind.PERSON_AT_THE_CLIENT]
)
def test_rule_31_a_login_that_names_any_other_actor_adds_nothing(waiting, arrival, kind):
    found = add_an_acceptance(waiting.record, Names(Actor(kind, "someone")), arrival())
    assert found.taken is not Taken.STORED
    assert waiting.of(Accepted) == []
