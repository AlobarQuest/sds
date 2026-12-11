"""Rule 21: any step can be run a second time without doing harm. A close or a cancel built from
the same record is the same entry, so two of them in the same place are one. One built from a newer
record says something else, so it loses the race to the one before it, and is refused as already
closed or cancelled, not an error."""

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.closing import CantClose
from sds.orchestrator.entries import Made
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import Spy
from tests.orchestrator.closed_entry_text.conftest import MADE, NOTHING_MADE, cancel, close, ended
from tests.orchestrator.closed_entry_text.test_rule_6 import budget_runs_out_at
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import candidate

ACTS = {
    "cancel": (cancel, Refusal.CANT_CANCEL, CantCancel.CANCELLED),
    "close": (close, Refusal.CANT_CLOSE, CantClose.CLOSED),
}


def at_make_with_nothing_made(how):
    if how == "cancel":
        return Watching(commits={}).run_to(Stage.MAKE)
    return budget_runs_out_at(Stage.MAKE, commits={})


def made(flow):
    return Made(
        work=flow.work,
        stage=Stage.MAKE,
        round=1,
        by=flow.module_actor,
        at=flow.now,
        candidate=candidate(commit=COMMIT),
    )


@pytest.mark.parametrize("how", ACTS)
def test_rule_21_a_second_take_of_the_same_act_does_no_harm(how):
    send, refusal, why = ACTS[how]
    flow = at_make_with_nothing_made(how)
    assert send(flow) == STORED
    kept = list(flow.record.kept)
    answer = send(flow)
    assert (answer.taken, answer.reason) == (Taken.REFUSED, f"{refusal.value}: {why.value}")
    assert flow.record.kept == kept


@pytest.mark.parametrize("how", ACTS)
def test_rule_21_two_acts_built_from_the_same_record_are_one_entry(how):
    send, _, _ = ACTS[how]
    flow = at_make_with_nothing_made(how)
    racing = Spy(flow.record, before_add=lambda: send(flow))
    assert send(flow, record=racing) == STORED
    assert ended(flow).account == NOTHING_MADE


@pytest.mark.parametrize("how", ACTS)
def test_rule_21_an_act_built_from_a_newer_record_wins_and_the_older_is_refused(how):
    send, refusal, why = ACTS[how]
    flow = at_make_with_nothing_made(how)

    def newer():
        flow.record.add(made(flow))
        assert send(flow) == STORED

    answer = send(flow, record=Spy(flow.record, before_add=newer))
    assert (answer.taken, answer.reason) == (Taken.REFUSED, f"{refusal.value}: {why.value}")
    assert ended(flow).account == MADE
