"""The add-an-acceptance path: its three answers, its order, each field it checks, and which round
the client may answer (D-132)."""

import secrets
from datetime import datetime

import pytest

from sds.decide.add_an_answer import LARGEST_NUMBER
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.intake.keeping import KEY_TEXT_BYTES, REQUEST_TEXT_BYTES
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.entries import Accepted, Answer, NotAccepted, Outcome, StageLine
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance
from tests.decide.conftest import WHO_ANSWERED
from tests.orchestrator.not_accepted.conftest import REASON
from tests.release.acceptance.conftest import (
    CASES,
    COULDNT_READ,
    RaisesOnRead,
    Spy,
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


# Its order.


@pytest.mark.parametrize("arrived", [None, "an acceptance", {"work": "w"}])
def test_what_isnt_an_acceptance_is_refused_before_the_record_is_read(flow, checker, arrived):
    found = add_an_acceptance(RaisesOnRead(), checker, arrived)
    assert found.refusal is Refusal.NOT_AN_ANSWER


def test_a_token_that_isnt_a_secrets_value_is_refused(flow, checker, arrival):
    found = add_an_acceptance(RaisesOnRead(), checker, arrival(token="a token"))
    assert found.refusal is Refusal.NOT_AN_ANSWER


@pytest.mark.parametrize(
    "changes",
    [{}, {"round": True, "work": "", "answer": "approve", "reason": 3}],
    ids=["whole", "every field wrong"],
)
def test_the_token_is_checked_before_anything_else_is_read(flow, accept, changes):
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    found = accept(record=RaisesOnRead(), token=unknown, **changes)
    assert found.refusal is Refusal.LOGIN_REFUSED


def test_the_fields_are_checked_before_the_record_is_read(waiting, accept):
    spy = Spy(waiting.record)
    found = accept(record=spy, round=0)
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert spy.calls == []


def test_the_record_is_read_before_the_acceptance_is_added_and_after(waiting, accept):
    spy = Spy(waiting.record)
    assert accept(record=spy) == STORED
    assert spy.calls == ["entries", "add", "entries"]


# Each field.


NOT_WHOLE = {
    "a round that's true": {"round": True},
    "a round as text": {"round": "1"},
    "round 0": {"round": 0},
    "a round over the largest": {"round": LARGEST_NUMBER + 1},
    "no round": {"round": None},
    "approve": {"answer": Answer.APPROVE},
    "accept as text": {"answer": "accept"},
    "a reason with accept": {"reason": "it's right"},
    "a blank reason": {"answer": Acceptance.NOT_ACCEPT, "reason": "  "},
    "an empty reason": {"answer": Acceptance.NOT_ACCEPT, "reason": ""},
    "a reason that isn't text": {"answer": Acceptance.NOT_ACCEPT, "reason": 3},
    "a blank name": {"work": " "},
    "a name that isn't text": {"work": 7},
    "a time with no zone": {"at": datetime(2026, 1, 1)},
    "a time that isn't one": {"at": "2026-01-01"},
}


@pytest.mark.parametrize("changes", NOT_WHOLE.values(), ids=NOT_WHOLE.keys())
def test_a_field_that_isnt_whole_is_refused_and_adds_nothing(waiting, accept, changes):
    found = accept(**changes)
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert answers(waiting) == []


def test_the_largest_round_is_whole(waiting, accept):
    is_cant_accept(accept(round=LARGEST_NUMBER), CantAccept.NOT_THIS_ROUND)


CANT_BE_KEPT = {
    "a name over its cap": {"work": "w" * (KEY_TEXT_BYTES + 1)},
    "a reason over its cap": {"reason": "r" * (REQUEST_TEXT_BYTES + 1)},
    "a NUL in the reason": {"reason": "a NUL \x00 here"},
    "half a pair in the reason": {"reason": "half \ud83d a pair"},
    "a NUL in the name": {"work": "a NUL \x00 here"},
}


@pytest.mark.parametrize("changes", CANT_BE_KEPT.values(), ids=CANT_BE_KEPT.keys())
def test_what_the_record_cant_keep_is_refused(waiting, accept, changes):
    found = accept(answer=Acceptance.NOT_ACCEPT, **changes)
    assert found.refusal is Refusal.CANT_BE_KEPT
    assert answers(waiting) == []


def test_a_reason_over_its_cap_is_refused_even_with_accept(waiting, accept):
    """The caps come before the fields are read whole."""
    found = accept(reason="r" * (REQUEST_TEXT_BYTES + 1))
    assert found.refusal is Refusal.CANT_BE_KEPT


@pytest.mark.parametrize("field", ["work", "reason"])
def test_a_field_that_holds_the_token_is_refused(waiting, accept, token, field):
    found = accept(answer=Acceptance.NOT_ACCEPT, **{field: f"text {token.reveal()}"})
    assert found.refusal is Refusal.A_SECRET
    assert token.reveal() not in repr(found)
    assert answers(waiting) == []


@pytest.mark.parametrize(
    ("kind", "value"), SECRET_SAMPLES, ids=[kind for kind, _ in SECRET_SAMPLES]
)
def test_a_reason_with_a_secrets_shape_is_refused_by_the_screen(waiting, accept, kind, value):
    found = accept(answer=Acceptance.NOT_ACCEPT, reason=f"because {value}")
    assert found.refusal is Refusal.A_SECRET
    assert kind in found.reason
    assert value not in repr(found)
    assert answers(waiting) == []


def test_a_clean_reason_passes_the_screen(waiting, accept):
    assert accept(answer=Acceptance.NOT_ACCEPT, reason="because the totals are wrong") == STORED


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
