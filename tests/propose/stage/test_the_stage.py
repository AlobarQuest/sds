"""Propose's stage, given what the record holds: it asks a model for a draft, and is done once a
proposal version is there. It reads the request, never a model's words."""

from datetime import UTC, datetime

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall
from sds.orchestrator.entries import CaseForTheWarden, Outcome, Proposed, Requested
from sds.orchestrator.stage_contract import Given, contract_problems
from sds.orchestrator.stages import Stage
from sds.propose.draft import DRAFT_PARTS, FLAG, Drafted, read_draft
from sds.propose.stage import ASK, DRAFT_CALL, OtherWorkNotSettledError, ProposeStage
from tests.propose.draft.conftest import CLIENT, MEMBER, reply

AT = datetime(2026, 1, 1, tzinfo=UTC)
WORK = "work-1"
ASKED = "Add a page that lists the open invoices."
PERSON = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a person")
MODEL = Actor(ActorKind.MODEL, "model-1")


def request():
    return Requested(
        work=WORK,
        stage=Stage.INTAKE,
        round=1,
        by=PERSON,
        at=AT,
        text=ASKED,
        client=CLIENT,
        member=MEMBER,
    )


def proposed(number=1, restatement="Add a page of invoices."):
    answer = read_draft(reply(restatement=restatement), client=CLIENT, member=MEMBER, size_limit=3)
    assert type(answer) is Drafted
    return Proposed(
        work=WORK,
        stage=Stage.PROPOSE,
        round=1,
        by=MODEL,
        at=AT,
        number=number,
        version=answer.version,
    )


def given(*entries):
    return Given(WORK, Stage.PROPOSE, 1, tuple(entries))


def test_it_is_propose():
    assert ProposeStage().stage is Stage.PROPOSE


def test_with_no_proposal_version_it_asks_a_model_for_a_draft_of_the_request():
    returned = ProposeStage().run(given(request()))
    assert returned.outcome is Outcome.CALL
    call = returned.call
    assert type(call) is ModelCall
    assert call.name == DRAFT_CALL
    assert call.ask == f"{ASK}\n\n{ASKED}"
    assert call.passes == ()
    assert returned.names == ()
    assert contract_problems(given(request()), returned) == ()


def test_its_ask_names_each_part_of_a_draft_the_flag_and_each_case():
    for word in (*DRAFT_PARTS, FLAG, *(case.value for case in CaseForTheWarden)):
        assert word in ASK


@pytest.mark.parametrize("number", [1, 2])
def test_with_a_proposal_version_it_is_done_and_names_only_its_number(number):
    returned = ProposeStage().run(given(request(), proposed(number)))
    assert returned.outcome is Outcome.DONE
    assert returned.call is None
    assert returned.names == ()
    assert returned.facts == ()
    assert str(number) in returned.line
    assert contract_problems(given(request(), proposed(number)), returned) == ()


def test_two_versions_that_differ_only_in_their_text_give_back_the_same():
    first = ProposeStage().run(given(request(), proposed(restatement="Add invoices.")))
    second = ProposeStage().run(given(request(), proposed(restatement="Add receipts.")))
    assert first == second


def test_a_proposal_version_of_another_round_is_not_this_rounds():
    other = Given(WORK, Stage.PROPOSE, 2, (request(), proposed()))
    assert ProposeStage().run(other).outcome is Outcome.CALL


def test_work_with_no_request_is_refused_by_name():
    with pytest.raises(OtherWorkNotSettledError, match="what Propose takes in for other work"):
        ProposeStage().run(given())


def test_the_same_given_gives_back_the_same():
    assert ProposeStage().run(given(request())) == ProposeStage().run(given(request()))
