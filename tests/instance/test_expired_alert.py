"""The alarm's alert for a proposal version that expired unanswered at Decide (rule 21): said from
the record's `Expired` entry, and couldn't check when the record holds none."""

from sds.identity_and_secrets.values import Fingerprint
from sds.instance.alarm import Answer
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import Expired
from sds.orchestrator.stages import Stage
from tests.instance.conftest import INSTANCE

EXPIRED = Step(StepKind.EXPIRED, "proposal version 1 expired unanswered")


def test_an_expired_alert_names_the_work_and_the_version(alarm, record, hub, start):
    record.arrived("work-a", Stage.DECIDE)
    record.add(
        Expired(
            work="work-a",
            stage=Stage.DECIDE,
            round=1,
            by=INSTANCE,
            at=start,
            number=2,
            fingerprint=Fingerprint("0" * 64),
        )
    )
    [answer] = alarm.run(start, ["work-a"], {"work-a": EXPIRED})
    assert answer.answer is Answer.ALERTED
    [sent] = hub.sent
    assert sent["title"] == "Work expired unanswered at Decide: work-a"
    assert sent["message"] == (
        "work-a's proposal version 2 expired at Decide with no answer from the client, so the "
        "work ends and nothing changes."
    )


def test_an_expired_step_the_record_doesnt_hold_is_couldnt_check(alarm, record, hub, start):
    record.arrived("work-a", Stage.DECIDE)
    [answer] = alarm.run(start, ["work-a"], {"work-a": EXPIRED})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: StepNotInRecordError"
    assert hub.sent == []
