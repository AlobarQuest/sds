"""The add-an-acceptance path: what it adds, and which round the client may answer (D-132). The
order of its checks and each field it checks are rule 30's, in `test_rule_30.py`."""

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.entries import Accepted, NotAccepted, Outcome, StageLine
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival
from tests.decide.conftest import WHO_ANSWERED
from tests.orchestrator.not_accepted.conftest import REASON
from tests.release.acceptance.conftest import (
    CASES,
    COULDNT_READ,
    is_cant_accept,
)


def answers(flow):
    return flow.of(Accepted) + flow.of(NotAccepted)


def test_an_acceptance_is_stored_at_release_in_its_round(waiting, accept):
    assert accept() == STORED
    [entry] = answers(waiting)
    assert entry == Accepted(
        work=waiting.work, stage=Stage.RELEASE, round=1, by=WHO_ANSWERED, at=waiting.now
    )
    assert entry.at == waiting.now


@pytest.mark.parametrize("reason", [REASON, None])
def test_not_accepting_is_stored_with_its_reason_as_it_arrived(waiting, accept, reason):
    assert accept(answer=Acceptance.NOT_ACCEPT, reason=reason) == STORED
    [entry] = answers(waiting)
    assert type(entry) is NotAccepted
    assert (entry.stage, entry.round, entry.by, entry.reason) == (
        Stage.RELEASE,
        1,
        WHO_ANSWERED,
        reason,
    )


def test_an_acceptance_adds_nothing_else(waiting, accept):
    before = list(waiting.record.kept)
    accept()
    assert waiting.record.kept[: len(before)] == before
    assert len(waiting.record.kept) == len(before) + 1


def test_the_acceptances_values_are_the_wire_s():
    assert {each.value for each in Acceptance} == {"accept", "not_accept"}


# Which round the client may answer.


def test_a_work_no_entry_names_is_refused_as_no_such_work(flow, accept):
    assert accept(work="no-work-goes-by-this-name").refusal is Refusal.NO_SUCH_WORK


def test_work_not_yet_in_the_flow_is_couldnt_check(flow, accept):
    flow.record.add(
        StageLine(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=flow.instance,
            at=flow.now,
            outcome=Outcome.DONE,
            line="a line before any move",
        )
    )
    found = accept()
    assert found.taken is Taken.COULDNT_CHECK
    assert "entered the flow" in found.reason


@pytest.mark.parametrize("case", CASES.keys(), ids=[str(case) for case in CASES])
def test_each_case_the_client_cant_answer_is_named_and_adds_nothing(flow, accept, case):
    setup, round, answer = CASES[case]
    setup(flow)
    before = answers(flow)
    found = accept(round=round, answer=answer)
    if case == COULDNT_READ:
        assert found.taken is Taken.COULDNT_CHECK
        assert "Intake" in found.reason
    else:
        is_cant_accept(found, case)
    assert answers(flow) == before


def test_an_earlier_round_is_refused(flow, accept):
    flow.stages[Stage.VERIFY].script = lambda given: (
        Returned(Outcome.FAILED, "Verify failed")
        if given.round == 1
        else Returned(Outcome.DONE, "Verify was done")
    )
    flow.run()
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    is_cant_accept(accept(round=1), CantAccept.NOT_THIS_ROUND)
    assert accept(round=2) == STORED


@pytest.mark.parametrize("on", ["entries", "add"])
def test_a_record_that_fails_is_couldnt_check_naming_the_error_s_type(waiting, accept, on):
    class Failing:
        def entries(self, work):
            if on == "entries":
                raise OSError(f"the database went away holding {work}")
            return waiting.record.entries(work)

        def add(self, entry):
            raise OSError(f"the database went away holding {entry.work}")

    found = accept(record=Failing())
    assert found.taken is Taken.COULDNT_CHECK
    assert "OSError" in found.reason
    assert waiting.work not in found.reason


def test_an_arrival_s_repr_holds_neither_the_token_nor_the_reason(arrival, token):
    shown = repr(arrival(reason=REASON))
    assert token.reveal() not in shown
    assert REASON not in shown
    assert type(arrival()) is AcceptanceArrival
