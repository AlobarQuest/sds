"""Where the work stands: a call to a person at the client at Decide is answered by the client's
answer in its round, and by nothing else; no other call is."""

from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.values import fingerprint_of
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Call, ModelCall, PersonCall
from sds.orchestrator.entries import Answer, Answered, Called, Moved
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage

WORK = "work-1"
AT = datetime(2026, 1, 1, tzinfo=UTC)
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
TO_THE_CLIENT = PersonCall(name="any name", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)


def moved(stage, round=1):
    return Moved(work=WORK, stage=stage, round=round, by=INSTANCE, at=AT)


def called(call: Call = TO_THE_CLIENT, stage=Stage.DECIDE, round=1):
    return Called(work=WORK, stage=stage, round=round, by=INSTANCE, at=AT, call=call)


def answered(round=1, answer=Answer.APPROVE):
    return Answered(
        work=WORK,
        stage=Stage.DECIDE,
        round=round,
        by=CLIENT,
        at=AT,
        number=1,
        fingerprint=fingerprint_of("a version"),
        answer=answer,
    )


def unanswered(*entries):
    place = where_it_stands(WORK, entries)
    assert place is not None
    return place.unanswered


def test_a_call_to_the_client_at_decide_waits_until_an_answer():
    call = called()
    assert unanswered(moved(Stage.DECIDE), call) == call


@pytest.mark.parametrize("answer", list(Answer))
@pytest.mark.parametrize("answer_first", [True, False])
def test_the_clients_answer_in_its_round_ends_the_call_to_the_client(answer, answer_first):
    entries = [called(), answered(answer=answer)]
    if answer_first:
        entries.reverse()
    assert unanswered(moved(Stage.DECIDE), *entries) is None


def test_an_answer_of_another_round_doesnt_end_the_call():
    entries = (moved(Stage.DECIDE), answered(round=1), moved(Stage.DECIDE, 2), called(round=2))
    assert unanswered(*entries) == entries[-1]


def test_an_answer_doesnt_end_a_call_to_the_warden():
    to_the_warden = called(PersonCall(name="any name", ask="?", of=ActorKind.WARDEN))
    assert unanswered(moved(Stage.DECIDE), to_the_warden, answered()) == to_the_warden


def test_an_answer_doesnt_end_a_call_to_a_model_at_decide():
    to_a_model = called(ModelCall(name="any name", ask="?"))
    assert unanswered(moved(Stage.DECIDE), to_a_model, answered()) == to_a_model


def test_an_answer_doesnt_end_a_call_to_the_client_at_another_stage():
    entries = (moved(Stage.DECIDE), answered(), moved(Stage.MAKE), called(stage=Stage.MAKE))
    assert unanswered(*entries) == entries[-1]
