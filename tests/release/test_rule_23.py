"""Rule 23 at Release: no error and no entry holds the write's reason or any of GitHub's words."""

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.modules.github.write_answers import GITHUBS_REASON, Put, PutAnswer, Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.this_round import TRIES, try_name
from sds.record.rows import row_of
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.secret_screen import texts_in
from sds.release.stage import (
    PUT,
    ActedOnError,
    BrokenGuaranteeError,
    CouldntCheckError,
    NotBuiltError,
)
from tests.release.conftest import ANSWERS, MARKER, AtRelease, put_reply

RAISES = {
    "done": NotBuiltError,
    "already there": NotBuiltError,
    "refused: BRANCH_MOVED": NotBuiltError,
    "refused: CANDIDATE": BrokenGuaranteeError,
    "refused: GITHUB": NotBuiltError,
    "couldn't check": CouldntCheckError,
}
# Couldn't check is asked again, so it raises after its last try.
TRIED = {name: TRIES if name == "couldn't check" else 1 for name in ANSWERS}


@pytest.mark.parametrize("name", ANSWERS)
def test_rule_23_no_error_holds_the_writes_reason(name):
    at = AtRelease()
    for number in range(1, TRIED[name] + 1):
        at.reply(put_reply(ANSWERS[name]), name=try_name(PUT, number))
    raised = at.raised(RAISES[name])
    assert MARKER not in str(raised)


def test_rule_23_an_error_about_what_was_acted_on_names_none_of_it():
    reply = put_reply(ANSWERS["done"], acted_on=(MARKER,))
    assert MARKER not in str(AtRelease().reply(reply).raised(ActedOnError))


@pytest.mark.parametrize("name", ANSWERS)
def test_rule_23_the_record_never_holds_the_writes_reason(releasing, name):
    releasing.answer = ANSWERS[name]
    releasing.to_the_reply()
    if TRIED[name] > 1:
        releasing.through_the_tries()
    releasing.raised(RAISES[name])
    assert all(MARKER not in repr(entry) for entry in releasing.flow.record.kept)


# Each secret's shape that GitHub's reason can hold, by its place in the list.
FITS = [
    number
    for number, (_, value) in enumerate(SECRET_SAMPLES)
    if GITHUBS_REASON.fullmatch(f"Refused {value}") is not None
]


@pytest.mark.parametrize("shape", FITS, ids=lambda number: SECRET_SAMPLES[number][0])
def test_rule_23_githubs_reason_with_a_secrets_shape_stops_the_work_at_the_records_screen(
    releasing, shape
):
    kind, value = SECRET_SAMPLES[shape]
    message = f"Refused {value}"
    releasing.answer = PutAnswer(
        "made-up", Put.REFUSED, why=Why.GITHUB, reason=MARKER, githubs_reason=message
    )
    flow = releasing.to_release()
    assert flow.step().kind is StepKind.RAN
    step = flow.step()
    assert step.kind is StepKind.STOPPED
    assert kinds_in(step.reason) == []
    assert step.reason == f"the reply to {try_name(PUT, 1)} holds a secret's shape: {kind}"
    assert releasing.replies() == []
    assert not any(kinds_in(text) for entry in flow.record.kept for text in texts_in(row_of(entry)))
