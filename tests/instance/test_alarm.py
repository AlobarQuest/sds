"""The work alarm's alerts: what they say, and the answers that aren't a rule's."""

from datetime import datetime, timedelta

import pytest

from sds.instance.alarm import Alarm, Answer, WorkAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden, Requested
from sds.orchestrator.says_why import SaysWhyError
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY


def test_a_past_limit_alert_names_the_work_the_stage_and_the_limit(alarm, record, hub, late):
    record.arrived("work-a", Stage.RELEASE)
    alarm.run(late, ["work-a"])
    [sent] = hub.sent
    assert sent["title"] == "Work past its time limit at Release: work-a"
    assert sent["message"] == (
        "work-a's time at Release counts from 2026-01-01T00:00:00+00:00, and its limit there is "
        "1:00:00."
    )


def test_a_past_limit_alert_says_the_same_at_any_later_time(alarm, record, hub, late):
    record.arrived("work-a")
    alarm.run(late, ["work-a"])
    alarm.run(late + timedelta(days=2), ["work-a"])
    assert hub.sent[0] == hub.sent[1]


def test_a_stopped_alert_names_the_work_the_stage_and_the_reason(alarm, record, hub, start):
    record.stopped("work-a", "all 3 attempts failed", Stage.MAKE)
    alarm.run(start, ["work-a"], {"work-a": Step(StepKind.STOPPED, "all 3 attempts failed")})
    [sent] = hub.sent
    assert sent["title"] == "Work stopped at Make: work-a"
    assert sent["message"] == "work-a stopped at Make: all 3 attempts failed"
    assert sent["severity"] == "critical"


def test_a_refused_alert_names_the_work_the_stage_and_the_reason(alarm, record, hub, start):
    record.arrived("work-a", Stage.DECIDE)
    alarm.run(start, ["work-a"], {"work-a": Step(StepKind.REFUSED, "Decide isn't joined")})
    [sent] = hub.sent
    assert sent["title"] == "Work refused at Decide: work-a"
    assert (
        sent["message"] == "What happens next to work-a at Decide is refused: Decide isn't joined"
    )


def test_an_alerted_answer_names_its_key(alarm, record, late):
    record.arrived("work-a")
    [answer] = alarm.run(late, ["work-a"])
    assert answer.key == "sds:work:work-a:past_limit"
    assert answer.reason == ""


def test_a_key_the_caller_cant_give_is_couldnt_send_with_its_type(
    orchestrator, sender, record, hub, late
):
    class NoKey:
        def key(self, work, condition, count):
            raise LookupError(f"no key for {work}")

        def severity(self, work, condition):
            return "warning"

    record.arrived("work-a")
    record.arrived("work-b")
    answers = Alarm(orchestrator, sender, NoKey(), HELD_EVERY).run(late, ["work-a", "work-b"])
    assert len(answers) == 2
    for answer in answers:
        assert answer.answer is Answer.COULDNT_SEND
        assert answer.reason == "the caller gave no key or severity: LookupError"
    assert hub.sent == []


def test_a_sender_that_raises_is_couldnt_send_and_the_pass_goes_on(
    alarm, sender, record, late, monkeypatch
):
    tried = []

    def raises(alert):
        tried.append(alert)
        raise OSError("the network went away")

    monkeypatch.setattr(sender, "send", raises)
    record.arrived("work-a")
    record.arrived("work-b")
    answers = alarm.run(late, ["work-a", "work-b"])
    assert len(answers) == 2
    for answer in answers:
        assert answer.answer is Answer.COULDNT_SEND
        assert answer.reason == "the sender raised: OSError"
    assert len(tried) == 2


def test_a_stopped_step_the_record_doesnt_hold_is_couldnt_check(alarm, record, hub, start):
    record.arrived("work-a")
    [answer] = alarm.run(start, ["work-a"], {"work-a": Step(StepKind.STOPPED, "stopped")})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: StepNotInRecordError"
    assert hub.sent == []


def test_a_record_that_raises_for_a_reason_is_couldnt_check_saying_it_and_not_its_text(
    alarm, record, start
):
    record.arrived("work-a")
    record.raises = SaysWhyError("zz-text-of-the-error", ("the record's database can't be read",))
    [answer] = alarm.run(start, ["work-a"])
    assert answer.reason == (
        "the work couldn't be checked: SaysWhyError; the record's database can't be read"
    )


def test_a_stopped_alert_gives_the_records_reason(alarm, record, hub, start):
    record.stopped("work-a", "the record's reason")
    alarm.run(start, ["work-a"], {"work-a": Step(StepKind.STOPPED, "an older reason")})
    [sent] = hub.sent
    assert sent["message"] == "work-a stopped at Make: the record's reason"


def test_a_step_that_isnt_a_step_refuses_the_pass(alarm, record, hub, late):
    record.arrived("work-a")
    with pytest.raises(ValueError, match="not a step"):
        alarm.run(late, ["work-a"], {"work-a": "stopped"})
    assert hub.sent == []


def test_one_work_id_given_as_text_refuses_the_pass(alarm, record, hub, late):
    record.arrived("work-a")
    with pytest.raises(ValueError, match="not one id"):
        alarm.run(late, "work-a")
    assert hub.sent == []


def test_a_time_with_no_time_zone_refuses_the_pass(alarm, record, hub):
    record.arrived("work-a")
    with pytest.raises(ValueError, match="time zone"):
        alarm.run(datetime(2026, 1, 2), ["work-a"])
    assert hub.sent == []


def test_an_answer_has_three_ways_to_go_and_isnt_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(Answer.ALERTED)


def test_an_answer_is_held_to_its_shape():
    with pytest.raises(ValueError):
        WorkAnswer("work-a", Answer.ALERTED)
    with pytest.raises(ValueError):
        WorkAnswer("work-a", Answer.COULDNT_CHECK)
    with pytest.raises(ValueError):
        WorkAnswer("work-a", Answer.NOTHING_TO_RAISE, reason="something")


@pytest.mark.parametrize("case", CaseForTheWarden)
@pytest.mark.parametrize(
    "by", [Actor(ActorKind.MODEL, "model-1"), Actor(ActorKind.MODULE, "a-check")]
)
def test_a_came_to_the_warden_alert_names_the_case_and_who_called_it(
    alarm, record, hub, start, case, by
):
    typed = "a made-up request the client typed"
    record.add(
        Requested(
            work="work-a",
            stage=Stage.INTAKE,
            round=1,
            by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client"),
            at=start,
            text=typed,
            client="a client",
            member="member-1",
        )
    )
    record.arrived("work-a", Stage.PROPOSE)
    record.add(
        CameToTheWarden(work="work-a", stage=Stage.PROPOSE, round=1, by=by, at=start, case=case)
    )
    step = Step(StepKind.CAME_TO_THE_WARDEN, typed)
    alarm.run(start, ["work-a"], {"work-a": step})
    [sent] = hub.sent
    assert sent["title"] == "Work came to the Warden at Propose: work-a"
    assert sent["message"] == (
        f"work-a came to the Warden at Propose: the request is {case.value}, called by "
        f"{by.kind.value} {by.name}"
    )
    assert typed not in sent["title"] + sent["message"]
