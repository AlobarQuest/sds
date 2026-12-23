"""Rule 23, the alarm's part and the settings': a secret never leaves in an alert, a pass's
answers, or a setting's refusal.

A stop's reason passed the record's screen, and a refused step's reason never went to the record,
so the sender's own screen is what holds a secret's shape back. The pass names an error's type,
never its message. Each secret's shape comes from `sds.record.secret_samples`, joined from pieces
when the tests run.
"""

import pytest

from sds.instance.alarm import Answer
from sds.instance.kinds import BoundedName, HttpsAddress, PrivateName, WrongTypeError
from sds.orchestrator.conveyor import Step, StepKind
from sds.record.secret_samples import SECRET_SAMPLES

KINDS = [StepKind.STOPPED, StepKind.REFUSED]


@pytest.mark.parametrize("kind", KINDS, ids=[kind.name for kind in KINDS])
@pytest.mark.parametrize(
    "shape", range(len(SECRET_SAMPLES)), ids=[kind for kind, _ in SECRET_SAMPLES]
)
def test_rule_23_a_reason_holding_a_secrets_shape_never_reaches_alert_hub(
    alarm, record, hub, start, kind, shape
):
    named, sample = SECRET_SAMPLES[shape]
    reason = f"before {sample} after"
    if kind is StepKind.STOPPED:
        record.stopped("work-a", reason)
    else:
        record.arrived("work-a")
    [answer] = alarm.run(start, ["work-a"], {"work-a": Step(kind, reason)})
    assert answer.answer is Answer.COULDNT_SEND
    assert named in answer.reason
    assert sample not in answer.reason
    assert sample not in repr(answer)
    assert hub.sent == []


def test_rule_23_a_record_error_is_named_by_its_type_and_never_its_message(
    alarm, record, hub, late
):
    _, sample = SECRET_SAMPLES[0]
    record.raises = RuntimeError(f"the record's address holds {sample}")
    [answer] = alarm.run(late, ["work-a"])
    assert answer.answer is Answer.COULDNT_CHECK
    assert "RuntimeError" in answer.reason
    assert sample not in repr(answer)
    assert hub.sent == []


# The settings' part: no refusal of an address or a name repeats what the file said.

HIDDEN = "hidden-9f3a"
SERVICE = HttpsAddress(name="service", meaning="Where the service is.")
WHO = BoundedName(name="who", meaning="Which one.", longest=40)
CONTAINER = PrivateName(name="container", meaning="Which container.")


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (SERVICE, f'"http://{HIDDEN}.example.test/"'),
        (SERVICE, f'"https://{HIDDEN}@login.example.test/"'),
        (SERVICE, f'"https://login.example.test/?{HIDDEN}"'),
        (SERVICE, f'["https://{HIDDEN}.example.test/"]'),
        (SERVICE, f'"https://login.example.test/{SECRET_SAMPLES[2][1]}/"'),
        (CONTAINER, f'"{HIDDEN}.example.test"'),
        (CONTAINER, f'["{HIDDEN}"]'),
        (WHO, f'"{HIDDEN} b"'),
        (WHO, f'"{HIDDEN}{"a" * 40}"'),
        (WHO, f'["{HIDDEN}"]'),
        (WHO, f'"{SECRET_SAMPLES[2][1]}"'),
    ],
)
def test_rule_23_a_refused_address_or_name_is_never_repeated(refused, setting, value):
    problems = refused(f"{setting.name} = {value}\n", setting)
    assert HIDDEN not in str(problems)
    assert SECRET_SAMPLES[2][1] not in str(problems)


def test_rule_23_a_wrong_type_is_refused_without_its_value():
    for setting in (SERVICE, WHO, CONTAINER):
        with pytest.raises(WrongTypeError) as refusal:
            setting.typed([HIDDEN])
        assert HIDDEN not in str(refusal.value)
