"""Rule 23 for the sets: a setting's value goes only in its set's ask. No line, stuck entry, error,
or other entry holds it, and the record's secret screen stops a set whose value has a secret's
shape before the secret store module is asked."""

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Proposed, Stopped
from sds.orchestrator.this_round import TRIES
from sds.record.rows import row_of
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.secret_screen import texts_in
from sds.release.calls import CouldntCheckError
from sds.release.deploy import READ
from sds.release.stage import BrokenGuaranteeError
from tests.orchestrator.conftest import InMemoryRecord
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import THE_PART, tried
from tests.release.after_the_merge.sets.conftest import (
    COULDNT_SET,
    FIRST,
    REFUSED_SET,
    SECOND,
    SET_FIRST,
    SET_SECOND,
    VALUE_MARK,
    VALUES,
    Setting,
    approved_version,
    headed,
    set_reply,
)

KIND, SHAPE = SECRET_SAMPLES[2]


def holds_the_value(entry):
    return any(VALUE_MARK in text for text in texts_in(row_of(entry)))


def outside_the_asks(setting):
    """Each entry the record keeps but the version and the sets' calls, which hold the values."""
    return [
        entry
        for entry in setting.flow.record.kept
        if not isinstance(entry, Proposed)
        and not (isinstance(entry, Called) and entry.call.name.startswith("the set of "))
    ]


def test_rule_23_through_a_release_no_entry_but_the_sets_asks_holds_a_value():
    setting = Setting()
    flow = setting.steps_to(READ)
    flow.step()
    flow.step()
    assert setting.release_lines() != []
    assert not any(holds_the_value(entry) for entry in outside_the_asks(setting))


def test_rule_23_a_refused_set_gives_the_work_out_as_stuck_with_no_value_kept():
    setting = Setting()
    setting.answers = {SET_SECOND: REFUSED_SET}
    flow = setting.steps_to(SET_SECOND)
    flow.step()
    assert flow.step().kind is StepKind.STUCK
    assert not any(holds_the_value(entry) for entry in outside_the_asks(setting))


def test_rule_23_no_error_holds_a_value():
    at = headed()
    for number in range(1, TRIES + 1):
        at.reply(set_reply(FIRST, COULDNT_SET), name=tried(SET_FIRST, number))
    with pytest.raises(CouldntCheckError) as tries_used:
        run_with(at, THE_PART)
    unread = headed().reply(set_reply(SECOND), name=SET_FIRST)
    with pytest.raises(CouldntCheckError) as not_asked:
        run_with(unread, THE_PART)
    without = headed(version=approved_version({FIRST: VALUES[FIRST]}))
    with pytest.raises(BrokenGuaranteeError) as no_value:
        run_with(without, THE_PART)
    for raised in (tries_used, not_asked, no_value):
        assert VALUE_MARK not in str(raised.value)


class LettingTheVersionIn(InMemoryRecord):
    """Screens every entry but the approved version, so a value with a secret's shape reaches a
    set's ask: the screen there is the one under test."""

    def screen(self, entry):
        if not isinstance(entry, Proposed):
            super().screen(entry)


def test_rule_23_the_records_screen_stops_a_set_whose_value_has_a_secrets_shape():
    setting = Setting(approved_version({FIRST: SHAPE, SECOND: VALUES[SECOND]}))
    flow = setting.flow
    record = LettingTheVersionIn()
    record.kept = list(flow.record.kept)
    flow.record = record
    setting.to_release()
    setting.at_release = True
    for _ in range(20):
        step = flow.step()
        if step.kind is StepKind.STOPPED:
            break
    assert step.kind is StepKind.STOPPED
    assert step.reason == f"the call {SET_FIRST} at Release holds a secret's shape: {KIND}"
    assert kinds_in(step.reason) == []
    [stopped] = flow.of(Stopped)
    assert stopped.reason == step.reason
    assert setting.sets_placed() == []
    assert [called for called in setting.calls() if called.call.name == SET_FIRST] == []
