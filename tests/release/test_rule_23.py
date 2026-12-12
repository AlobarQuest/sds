"""Rule 23 at Release: the module's `Replied` entry is the one home of GitHub's words. No error, no
outcome, no refused step, and no entry Release causes holds the write's reason or any of them."""

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.modules.github.write_answers import GITHUBS_REASON, Put, PutAnswer, Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Stuck
from sds.orchestrator.this_round import TRIES, try_name
from sds.record.rows import row_of
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.secret_screen import texts_in
from sds.release.stage import (
    PUT,
    ActedOnError,
    BrokenGuaranteeError,
    CouldntCheckError,
    NoReleasePartError,
)
from tests.release.conftest import ANSWERS, MARKER, AtRelease, put_reply

RAISES = {
    "done": NoReleasePartError,
    "already there": NoReleasePartError,
    "refused: CANDIDATE": BrokenGuaranteeError,
    "couldn't check": CouldntCheckError,
}
# Couldn't check is asked again, so it raises after its last try.
TRIED = {name: TRIES if name == "couldn't check" else 1 for name in RAISES}
# On the conveyor with the footprint reader taken away once the write's reply is in, a merge that
# landed is a refused step.
ON_THE_CONVEYOR = {
    "done": None,
    "already there": None,
    "refused: CANDIDATE": BrokenGuaranteeError,
    "couldn't check": CouldntCheckError,
}


@pytest.mark.parametrize("name", RAISES)
def test_rule_23_no_error_holds_the_writes_reason(name):
    at = AtRelease(part=None)
    for number in range(1, TRIED[name] + 1):
        at.reply(put_reply(ANSWERS[name]), name=try_name(PUT, number))
    raised = at.raised(RAISES[name])
    assert MARKER not in str(raised)


def test_rule_23_an_error_about_what_was_acted_on_names_none_of_it():
    reply = put_reply(ANSWERS["done"], acted_on=(MARKER,))
    assert MARKER not in str(AtRelease().reply(reply).raised(ActedOnError))


@pytest.mark.parametrize("name", ON_THE_CONVEYOR)
def test_rule_23_the_record_never_holds_the_writes_reason(releasing, name):
    releasing.answer = ANSWERS[name]
    flow = releasing.to_the_reply()
    if TRIED[name] > 1:
        releasing.through_the_tries()
    raises = ON_THE_CONVEYOR[name]
    if raises is None:
        flow.release_parts = None
        step = flow.step()
        assert step.kind is StepKind.REFUSED
        assert MARKER not in step.reason
    else:
        releasing.raised(raises)
    assert all(MARKER not in repr(entry) for entry in releasing.flow.record.kept)


def test_rule_23_the_branch_moved_line_and_fact_hold_none_of_the_writes_reason():
    """Neither the writer's reason nor the reason the module's reply is read with."""
    returned = AtRelease().reply(put_reply(ANSWERS["refused: BRANCH_MOVED"])).run()
    assert returned.outcome is Outcome.FAILED
    for reason in (MARKER, Why.BRANCH_MOVED.value):
        assert reason not in returned.line
        assert all(reason not in repr(fact) for fact in returned.facts)


# GitHub's own refusal, with its reason and its own words: Release gives the work out as stuck.
GITHUB_WORDS = "zz-githubs-own-words-k7"
STUCK = PutAnswer(
    "made-up", Put.REFUSED, why=Why.GITHUB, reason=MARKER, githubs_reason=GITHUB_WORDS
)


def test_rule_23_stuck_holds_none_of_the_reasons_words():
    returned = AtRelease().reply(put_reply(STUCK)).run()
    assert returned.outcome is Outcome.STUCK
    assert MARKER not in repr(returned)
    assert GITHUB_WORDS not in repr(returned)


def test_rule_23_the_stuck_entry_holds_none_of_the_reasons_words(releasing):
    releasing.answer = STUCK
    releasing.to_the_reply()
    assert releasing.flow.step().kind is StepKind.STUCK
    [stuck] = releasing.flow.of(Stuck)
    [replied] = releasing.replies()
    assert GITHUB_WORDS in repr(replied)
    for entry in releasing.flow.record.kept:
        if entry is not replied:
            assert MARKER not in repr(entry)
            assert GITHUB_WORDS not in repr(entry)
    assert GITHUB_WORDS not in stuck.said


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
