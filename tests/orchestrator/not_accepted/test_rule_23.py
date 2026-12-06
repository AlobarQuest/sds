"""Rule 23: the client's reason stays in its own entry. No line, other entry, or step's reason
holds it (D-132; Code Brain 5)."""

from dataclasses import fields

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import NotAccepted
from tests.orchestrator.conftest import GOING_ON
from tests.orchestrator.not_accepted.conftest import REASON, not_accepted


def texts_of(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, (tuple, list)):
        return [text for each in value for text in texts_of(each)]
    if hasattr(value, "__dataclass_fields__"):
        return [text for field in fields(value) for text in texts_of(getattr(value, field.name))]
    return []


def steps_until_still(flow):
    steps = []
    for _ in range(50):
        steps.append(flow.step())
        if steps[-1].kind not in GOING_ON:
            return steps
    raise AssertionError("the work never stopped moving")


def test_rule_23_the_reason_is_only_in_its_own_entry(flow):
    steps = steps_until_still(flow)
    not_accepted(flow)
    steps += steps_until_still(flow) + [flow.step()]
    assert steps[-1].kind is StepKind.FINISHED
    holding = [entry for entry in flow.record.kept if any(REASON in t for t in texts_of(entry))]
    assert [type(entry) for entry in holding] == [NotAccepted]
    assert not [step for step in steps if "zq-reason" in repr(step)]
