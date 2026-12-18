"""Rule 23: a secret never appears in the record or a log. A fact whose name holds a secret's
shape is refused before the record sees it, and a telling names the secret by the store's name, not
by the fact, which can say where the value was found."""

from sds.intake.answers import Refusal, Taken
from sds.intake.exposure_lane import ExposureReport
from sds.record.secret_samples import SECRET_SAMPLES
from tests.intake.exposure.conftest import NOW


def test_rule_23_a_fact_holding_a_secrets_shape_is_refused_and_nothing_is_kept(record, report):
    _kind, shaped = SECRET_SAMPLES[1]

    answer = report(fact=f"exposed: {shaped}")

    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.A_SECRET)
    assert shaped not in answer.reason
    assert record.kept == []


def test_rule_23_a_telling_holds_the_secrets_name_and_not_the_fact(report, lane):
    report(fact="found at a made-up place")

    [told] = lane().report(NOW)
    assert type(told) is ExposureReport
    assert "made-up place" not in repr((told.secret, told.member, told.reason))
