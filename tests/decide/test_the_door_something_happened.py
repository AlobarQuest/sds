"""The "add an answer" path at the door "something happened": the client may answer only once
Decide has asked them, in the round the work came to Decide in. An answer before that is refused by
name and never stored, so it can't use up the version's one answer. The same answer sent again is
`test_rule_21.py`'s."""

import pytest

from sds.decide.answering import CantAnswer
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModelCall, PersonCall
from sds.orchestrator.entries import Answer, Answered
from sds.orchestrator.stages import Stage
from tests.decide.conftest import WHO_ANSWERED, called, cant_answer


def test_an_answer_before_decides_call_is_refused_and_nothing_is_added(happened, answer):
    before = list(happened.record.kept)
    cant_answer(answer(), CantAnswer.NOT_ASKED)
    assert happened.record.kept == before


# A call to the client at another stage or in another round, and a call to someone else at Decide:
# none of them asks the client to answer here.
@pytest.mark.parametrize(
    "changed",
    [
        {"stage": Stage.PROPOSE},
        {"round": 2},
        {"call": PersonCall(name="approval", ask="Answer.", of=ActorKind.WARDEN)},
        {"call": ModelCall(name="approval", ask="Answer.")},
    ],
)
def test_an_answer_after_a_call_that_doesnt_ask_the_client_here_is_refused(
    happened, answer, changed
):
    happened.record.add(called(happened, **changed))
    before = list(happened.record.kept)
    cant_answer(answer(), CantAnswer.NOT_ASKED)
    assert happened.record.kept == before


@pytest.mark.parametrize("said", Answer)
def test_an_answer_after_decides_call_is_stored(asked, answer, arrival, said):
    assert answer(arrival(answer=said)) == STORED
    [entry] = asked.of(Answered)
    assert (entry.stage, entry.round, entry.answer, entry.by) == (
        Stage.DECIDE,
        1,
        said,
        WHO_ANSWERED,
    )


def test_a_second_different_answer_is_refused_and_the_first_stands(asked, answer, arrival):
    assert answer() == STORED
    found = answer(arrival(answer=Answer.REFUSE))
    assert found.refusal is Refusal.ANOTHER_ANSWER
    [entry] = asked.of(Answered)
    assert entry.answer is Answer.APPROVE


def test_an_answer_kept_with_no_call_before_it_is_refused_by_name(happened, answer, arrival):
    """The path never adds one, so it's built into the record by hand. A call after it doesn't make
    it count, and the same answer sent again isn't stored."""
    kept = Answered(
        work=happened.work,
        stage=Stage.DECIDE,
        round=1,
        by=WHO_ANSWERED,
        at=happened.now,
        number=1,
        fingerprint=arrival().fingerprint,
        answer=Answer.APPROVE,
    )
    happened.record.add(kept)
    happened.record.add(called(happened))
    before = list(happened.record.kept)
    cant_answer(answer(), CantAnswer.NOT_ASKED)
    assert happened.record.kept == before
