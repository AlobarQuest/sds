"""Rule 23, for work Release gives out as stuck: a reply whose GitHub reason has a secret's shape
stops the work at the record's screen, as before, and no stuck entry is added."""

from sds.modules.github.write_answers import GITHUBS_REASON, Put, PutAnswer, Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Stuck
from sds.record.secret_samples import SECRET_SAMPLES
from tests.release.conftest import MARKER

FITS = [value for _, value in SECRET_SAMPLES if GITHUBS_REASON.fullmatch(f"Refused {value}")]


def test_rule_23_a_secrets_shape_in_githubs_reason_stops_the_work_with_no_stuck_entry(releasing):
    releasing.answer = PutAnswer(
        "made-up", Put.REFUSED, why=Why.GITHUB, reason=MARKER, githubs_reason=f"Refused {FITS[0]}"
    )
    flow = releasing.to_release()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.STOPPED
    assert flow.step().kind is StepKind.STOPPED
    assert flow.of(Stuck) == []
    assert releasing.replies() == []
