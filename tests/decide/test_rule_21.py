"""Rule 21 at Decide. An answer's part: the same answer sent again is stored, and adds nothing, so
a retry is safe. It stays stored after the work moves on. The same holds at the door "something
happened", once Decide has asked the client.

Work never waits silently: past the reminder time, the instance reminds the client once, in the
record; past Decide's time limit, the version expires, the Warden gets an alert, and no answer after
it is an approval. A Decide that couldn't check never expires the work: it waits, past its limit."""

from datetime import timedelta

import pytest

from sds.decide.answering import CantAnswer
from sds.decide.stage import DecideStage
from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Answer, Answered, Expired, Outcome, Reminded, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.decide.conftest import cant_answer, to_decide

REMINDER = timedelta(minutes=20)


def test_rule_21_the_same_answer_again_is_stored_with_no_second_entry(at_decide, answer, arrival):
    sent = arrival(answer=Answer.REFUSE, reason="not this month")
    assert answer(sent) == STORED
    before = list(at_decide.record.kept)
    assert answer(sent) == STORED
    assert at_decide.record.kept == before


def test_rule_21_the_same_answer_later_with_another_time_adds_nothing(at_decide, answer, arrival):
    assert answer() == STORED
    later = arrival(at=at_decide.now.replace(hour=9))
    assert answer(later) == STORED
    assert len(at_decide.of(Answered)) == 1


def test_rule_21_the_same_answer_again_after_the_work_moved_on_is_stored(at_decide, answer):
    assert answer() == STORED
    at_decide.run_to(Stage.MAKE)
    before = list(at_decide.record.kept)
    assert answer() == STORED
    assert at_decide.record.kept == before


def test_rule_21_at_the_door_something_happened_the_same_answer_again_adds_nothing(asked, answer):
    assert answer() == STORED
    before = list(asked.record.kept)
    assert answer() == STORED
    assert asked.record.kept == before


@pytest.fixture
def waiting(at_decide):
    """The work at Decide, once Decide has asked the client, who hasn't answered."""
    flow = at_decide
    flow.stages[Stage.DECIDE] = DecideStage()
    flow.decide_reminder_after = REMINDER
    flow.person.script = lambda placed: None
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING
    return flow


def after(flow, waited):
    flow.now = flow.start + waited
    return flow.step()


def decides_lines(flow):
    return [line for line in flow.of(StageLine) if line.stage is Stage.DECIDE]


def test_rule_21_within_the_reminder_time_nothing_is_added(waiting):
    before = list(waiting.record.kept)
    assert after(waiting, REMINDER).kind is StepKind.WAITING
    assert waiting.record.kept == before


def test_rule_21_past_the_reminder_time_the_instance_reminds_the_client_once(waiting):
    step = after(waiting, REMINDER + timedelta(seconds=1))
    assert (step.kind, step.waits_for_the_client, step.alert) == (StepKind.WAITING, True, True)
    [reminded] = waiting.of(Reminded)
    assert (reminded.stage, reminded.round, reminded.number) == (Stage.DECIDE, 1, 1)
    assert reminded.by == waiting.instance
    before = list(waiting.record.kept)
    assert after(waiting, REMINDER * 2).kind is StepKind.WAITING
    assert len(waiting.of(Reminded)) == 1
    assert decides_lines(waiting) == []
    assert waiting.record.kept[len(before) :] == []


def test_rule_21_past_decides_limit_the_version_expires_and_the_warden_is_alerted(waiting):
    step = after(waiting, waiting.limits.of(Stage.DECIDE) + timedelta(seconds=1))
    assert (step.kind, step.alert) == (StepKind.EXPIRED, True)
    [expired] = waiting.of(Expired)
    assert (expired.stage, expired.round, expired.number) == (Stage.DECIDE, 1, 1)
    assert expired.fingerprint == fingerprint(VERSION)
    assert expired.by == waiting.instance
    assert waiting.step().kind is StepKind.RAN
    [line] = decides_lines(waiting)
    assert line.outcome is Outcome.NOTHING_NEEDED
    assert line.line == f"proposal version 1 ({fingerprint(VERSION)}) expired unanswered"
    assert APPROVED_BY.read(line.facts) is None


def test_rule_21_an_answer_after_the_expiry_is_refused_and_adds_nothing(waiting, answer):
    after(waiting, waiting.limits.of(Stage.DECIDE) + timedelta(seconds=1))
    before = list(waiting.record.kept)
    cant_answer(answer(), CantAnswer.EXPIRED)
    assert waiting.record.kept == before


def test_rule_21_an_approval_kept_after_the_expiry_is_no_approval(waiting, arrival):
    after(waiting, waiting.limits.of(Stage.DECIDE) + timedelta(seconds=1))
    [expired] = waiting.of(Expired)
    late = Answered(
        work=waiting.work,
        stage=Stage.DECIDE,
        round=1,
        by=waiting.client,
        at=waiting.now,
        number=1,
        fingerprint=expired.fingerprint,
        answer=Answer.APPROVE,
    )
    waiting.record.add(late)
    assert waiting.step().kind is StepKind.RAN
    [line] = decides_lines(waiting)
    assert line.outcome is Outcome.NOTHING_NEEDED
    assert "expired unanswered" in line.line


def test_rule_21_a_decide_that_couldnt_check_never_expires_the_work(flow):
    """Intake's line says no door, so Decide can't read which door the work came in at."""
    flow.stages[Stage.INTAKE].default_facts = False
    to_decide(flow)
    flow.stages[Stage.DECIDE] = DecideStage()
    flow.decide_reminder_after = REMINDER
    flow.now = flow.start + flow.limits.of(Stage.DECIDE) + timedelta(seconds=1)
    with pytest.raises(StageRaisedError):
        flow.step()
    assert flow.of(Expired) == [] and flow.of(Reminded) == []
    past = flow.orchestrator.past_limit(flow.work, flow.now)
    assert past is not None and past.stage is Stage.DECIDE
