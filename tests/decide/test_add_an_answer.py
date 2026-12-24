"""The "add an answer" path: its three answers, its order, which work may be answered, one answer
for each proposal version, and the races with the conveyor and with another answer."""

import secrets

import pytest

from sds.decide.answering import CantAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.entries import (
    Answer,
    Answered,
    Cancelled,
    Closed,
    Moved,
    Outcome,
    StageLine,
    Stopped,
)
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION, VERSION_2
from tests.decide.conftest import WHO_ANSWERED, proposed, requested, to_decide


class Spy:
    """A record that names each call. `first` runs before an add, to add what the conveyor or
    another answer would."""

    def __init__(self, record, first=None):
        self.record = record
        self.calls = []
        self.first = first

    def entries(self, work):
        self.calls.append("entries")
        return self.record.entries(work)

    def add(self, entry):
        self.calls.append("add")
        if self.first is not None:
            self.first()
        self.record.add(entry)


class Failing:
    def __init__(self, record, on):
        self.record, self.on = record, on

    def entries(self, work):
        if self.on == "entries":
            raise OSError("the database went away")
        return self.record.entries(work)

    def add(self, entry):
        raise OSError("the database went away")


def cant_answer(answer, why):
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_ANSWER
    assert why.value in answer.reason


@pytest.mark.parametrize("said", Answer)
def test_an_answer_is_stored_at_decide_in_the_round_where_the_work_stands(
    at_decide, answer, arrival, said
):
    assert answer(arrival(answer=said)) == STORED
    [entry] = at_decide.of(Answered)
    assert (entry.stage, entry.round, entry.number, entry.answer) == (Stage.DECIDE, 1, 1, said)
    assert entry.reason is None


def test_a_reason_is_kept_as_it_arrived(at_decide, answer, arrival):
    reason = "  Not now: the invoices page waits for the new menu.\n"
    assert answer(arrival(answer=Answer.REFUSE, reason=reason)) == STORED
    [entry] = at_decide.of(Answered)
    assert entry.reason == reason


def test_an_answer_adds_nothing_else(at_decide, answer):
    before = list(at_decide.record.kept)
    answer()
    assert at_decide.record.kept[: len(before)] == before
    assert [type(entry) for entry in at_decide.record.kept[len(before) :]] == [Answered]


def test_a_work_no_entry_names_is_refused_as_no_such_work(flow, answer, arrival):
    found = answer(arrival(work="no-such-work"))
    assert found.refusal is Refusal.NO_SUCH_WORK


def test_a_request_not_yet_in_the_flow_is_couldnt_check(flow, answer):
    flow.record.add(requested(flow))
    found = answer()
    assert found.taken is Taken.COULDNT_CHECK
    assert "hasn't entered the flow" in found.reason
    assert flow.of(Answered) == []


def test_work_that_came_in_because_something_happened_is_refused_before_decides_call(flow, answer):
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "intake was done", facts=(DOOR.said(Door.SOMETHING_HAPPENED),)
    )
    to_decide(flow)
    cant_answer(answer(), CantAnswer.NOT_ASKED)
    assert flow.of(Answered) == []


def test_a_door_that_cant_be_read_is_couldnt_check(flow, answer):
    flow.stages[Stage.INTAKE].default_facts = False
    to_decide(flow)
    found = answer()
    assert found.taken is Taken.COULDNT_CHECK
    assert "Intake" in found.reason
    assert flow.of(Answered) == []


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE])
def test_work_before_decide_is_refused(flow, answer, stage):
    flow.record.add(requested(flow))
    flow.run_to(Stage.PROPOSE)
    flow.record.add(proposed(flow))
    if stage is Stage.INTAKE:
        flow.record.kept = [entry for entry in flow.record.kept if entry.stage is Stage.INTAKE]
    cant_answer(answer(), CantAnswer.NOT_AT_DECIDE)
    assert flow.of(Answered) == []


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY, Stage.RELEASE])
def test_work_past_decide_is_refused(at_decide, answer, stage):
    at_decide.run_to(stage)
    cant_answer(answer(), CantAnswer.NOT_AT_DECIDE)
    assert at_decide.of(Answered) == []


def test_finished_work_is_refused(at_decide, answer):
    at_decide.run_accepted()
    cant_answer(answer(), CantAnswer.FINISHED)


def test_stopped_work_is_refused(at_decide, answer):
    at_decide.record.add(
        Stopped(
            work=at_decide.work,
            stage=Stage.DECIDE,
            round=1,
            by=at_decide.instance,
            at=at_decide.now,
            reason="a stop",
        )
    )
    cant_answer(answer(), CantAnswer.STOPPED)
    assert at_decide.of(Answered) == []


def test_cancelled_work_is_refused(at_decide, answer):
    at_decide.record.add(
        Cancelled(
            work=at_decide.work,
            stage=Stage.DECIDE,
            round=1,
            by=at_decide.client,
            at=at_decide.now,
        )
    )
    cant_answer(answer(), CantAnswer.CANCELLED)
    assert at_decide.of(Answered) == []


def test_work_the_warden_closed_at_decide_is_refused(at_decide, answer):
    at_decide.record.add(
        Closed(
            work=at_decide.work,
            stage=Stage.DECIDE,
            round=1,
            by=at_decide.warden,
            at=at_decide.now,
        )
    )
    cant_answer(answer(), CantAnswer.FINISHED)
    assert at_decide.of(Answered) == []


def test_work_whose_decide_has_its_line_is_refused(at_decide, answer):
    at_decide.step()
    assert at_decide.lines()[-1][0] is Stage.DECIDE
    cant_answer(answer(), CantAnswer.DECIDED)
    assert at_decide.of(Answered) == []


@pytest.mark.parametrize("number", [2, 7])
def test_a_number_with_no_stored_version_is_refused(at_decide, answer, arrival, number):
    cant_answer(answer(arrival(number=number)), CantAnswer.NO_SUCH_VERSION)
    assert at_decide.of(Answered) == []


def test_a_second_version_can_be_answered_by_its_own_number(at_decide, answer, arrival):
    """Proposal version 2, stored beside version 1, is answered by its number and fingerprint."""
    at_decide.record.add(proposed(at_decide, 2, VERSION_2))
    assert answer(arrival(number=2, fingerprint=fingerprint(VERSION_2))) == STORED
    [entry] = at_decide.of(Answered)
    assert (entry.number, entry.fingerprint) == (2, fingerprint(VERSION_2))


@pytest.mark.parametrize("on", ["entries", "add"])
def test_a_record_that_fails_is_couldnt_check_with_its_reason(at_decide, answer, on):
    found = answer(record=Failing(at_decide.record, on))
    assert found.taken is Taken.COULDNT_CHECK
    assert "OSError" in found.reason
    assert "went away" not in found.reason


def test_the_token_is_checked_before_the_record_is_read(at_decide, answer, arrival):
    spy = Spy(at_decide.record)
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    found = answer(arrival(token=unknown), record=spy)
    assert found.refusal is Refusal.LOGIN_REFUSED
    assert spy.calls == []


def test_the_fields_are_checked_before_the_record_is_read(at_decide, answer, arrival):
    spy = Spy(at_decide.record)
    found = answer(arrival(work="  "), record=spy)
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert spy.calls == []


def test_the_record_is_read_before_the_answer_is_added_and_after(at_decide, answer):
    spy = Spy(at_decide.record)
    assert answer(record=spy) == STORED
    assert spy.calls == ["entries", "add", "entries"]


def test_a_different_second_answer_is_refused_and_the_first_stands(at_decide, answer, arrival):
    assert answer() == STORED
    found = answer(arrival(answer=Answer.REFUSE))
    assert found.taken is Taken.REFUSED
    assert found.refusal is Refusal.ANOTHER_ANSWER
    [entry] = at_decide.of(Answered)
    assert entry.answer is Answer.APPROVE


@pytest.mark.parametrize("reason", ["not now", None])
def test_a_second_answer_with_another_reason_is_refused(at_decide, answer, arrival, reason):
    assert answer(arrival(answer=Answer.REFUSE, reason="too soon")) == STORED
    found = answer(arrival(answer=Answer.REFUSE, reason=reason))
    assert found.refusal is Refusal.ANOTHER_ANSWER
    [entry] = at_decide.of(Answered)
    assert entry.reason == "too soon"


def test_an_answer_that_loses_the_race_to_another_answer_is_refused(at_decide, answer, arrival):
    """Another answer to the same version is added between the path's read and its add."""
    other = Answered(
        work=at_decide.work,
        stage=Stage.DECIDE,
        round=1,
        by=WHO_ANSWERED,
        at=at_decide.start,
        number=1,
        fingerprint=fingerprint(VERSION),
        answer=Answer.REFUSE,
    )
    spy = Spy(at_decide.record, first=lambda: at_decide.record.add(other))
    found = answer(record=spy)
    assert found.refusal is Refusal.ANOTHER_ANSWER
    assert at_decide.of(Answered) == [other]


def test_an_answer_that_loses_the_race_to_decides_line_is_refused_and_kept_with_no_effect(
    at_decide, answer
):
    """Decide's line is added between the path's read and its add. A reader tells an answer with no
    effect by its place in the record: it's after the line."""
    found = answer(record=Spy(at_decide.record, first=at_decide.step))
    cant_answer(found, CantAnswer.DECIDED)
    [line] = [entry for entry in at_decide.of(StageLine) if entry.stage is Stage.DECIDE]
    [kept] = at_decide.of(Answered)
    entries = at_decide.record.entries(at_decide.work)
    assert entries.index(kept) > entries.index(line)


def test_an_answer_that_loses_the_race_to_a_stop_is_refused_and_kept_with_no_effect(
    at_decide, answer
):
    stopped = Stopped(
        work=at_decide.work,
        stage=Stage.DECIDE,
        round=1,
        by=at_decide.instance,
        at=at_decide.now,
        reason="a stop",
    )
    found = answer(record=Spy(at_decide.record, first=lambda: at_decide.record.add(stopped)))
    cant_answer(found, CantAnswer.STOPPED)
    [kept] = at_decide.of(Answered)
    entries = at_decide.record.entries(at_decide.work)
    assert entries.index(kept) > entries.index(stopped)


def test_an_answer_that_wins_the_race_to_decides_line_is_stored(at_decide, answer):
    """Decide's line is added just after the path's add: the answer came first."""

    class LineAfter(Spy):
        def add(self, entry):
            super().add(entry)
            at_decide.step()

    assert answer(record=LineAfter(at_decide.record)) == STORED
    entries = at_decide.record.entries(at_decide.work)
    [kept] = at_decide.of(Answered)
    assert isinstance(entries[entries.index(kept) + 1], StageLine)


def test_a_record_that_doesnt_hold_the_answer_after_adding_it_is_couldnt_check(at_decide, answer):
    class Drops(Spy):
        def add(self, entry):
            self.calls.append("add")

    found = answer(record=Drops(at_decide.record))
    assert found.taken is Taken.COULDNT_CHECK
    assert "doesn't hold" in found.reason
    assert at_decide.of(Answered) == []


def test_the_move_to_decide_is_where_its_round_comes_from(at_decide, answer):
    answer()
    [entry] = at_decide.of(Answered)
    [move] = [entry for entry in at_decide.of(Moved) if entry.stage is Stage.DECIDE]
    assert entry.round == move.round
