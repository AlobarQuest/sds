"""The conveyor records `Made` from Make's return (D-141, D-165 A): one entry, by the module whose
reply it rests on, with the candidate given back. Recording it doesn't end Make: the next step runs
the stage again, and its done writes Make's line. A refused return records nothing and says why."""

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Made, Outcome, Replied
from sds.orchestrator.stage_contract import (
    MADE_IN_A_MADE_ROUND,
    MADE_NO_CANDIDATE,
    MADE_ON_NO_REPLY,
    MADE_ON_NOT_MADE,
    MADE_WITH_MORE,
    NOT_MAKE,
    Making,
    Returned,
)
from sds.orchestrator.stages import Stage
from tests.orchestrator.made.conftest import CANDIDATE, WRITE, calls_then_makes, made


def to_the_reply(flow):
    """Take the work to Make, and step until the module's reply is in the record."""
    flow.run_to(Stage.MAKE)
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED


def test_made_is_recorded_by_the_module_with_the_candidate_given_back(flow):
    calls_then_makes(flow)
    to_the_reply(flow)
    step = flow.step()
    assert step.kind is StepKind.RAN
    [entry] = flow.of(Made)
    assert (entry.work, entry.stage, entry.round) == (flow.work, Stage.MAKE, 1)
    assert entry.by == flow.module_actor
    assert entry.candidate == CANDIDATE
    assert entry.at == flow.now


def test_recording_made_doesnt_end_make_and_the_next_steps_done_writes_its_line(flow):
    calls_then_makes(flow)
    to_the_reply(flow)
    flow.step()
    assert (Stage.MAKE, 1, Outcome.DONE) not in flow.lines()
    assert flow.step().kind is StepKind.RAN
    assert (Stage.MAKE, 1, Outcome.DONE) in flow.lines()
    assert len(flow.of(Made)) == 1


def test_the_work_goes_on_to_verify_with_what_make_made(flow):
    calls_then_makes(flow)
    flow.run_to(Stage.VERIFY)
    flow.step()
    [given] = flow.stages[Stage.VERIFY].given
    assert [entry.candidate for entry in given.entries if isinstance(entry, Made)] == [CANDIDATE]


def refused_after_the_reply(flow, returned):
    calls_then_makes(flow, returned=returned)
    to_the_reply(flow)
    kept = len(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert len(flow.record.kept) == kept
    assert flow.of(Made) == []
    return step.reason


@pytest.mark.parametrize(
    ("returned", "reason"),
    [
        (made(reply="another call"), MADE_ON_NO_REPLY),
        (made(candidate=CANDIDATE.content()), MADE_NO_CANDIDATE),
        (made(names=("member-1",)), MADE_WITH_MORE),
        (made(stuck_on=WRITE), MADE_WITH_MORE),
        (Returned(Outcome.DONE, "done", made=Making(WRITE, CANDIDATE)), MADE_ON_NOT_MADE),
    ],
    ids=["no reply", "no candidate", "with more", "stuck on", "another outcome"],
)
def test_a_refused_made_records_nothing_and_names_its_reason(flow, returned, reason):
    assert reason in refused_after_the_reply(flow, returned)


def test_a_round_that_already_has_made_records_no_other(flow):
    other = Candidate(commit="3" * 40, base="2" * 40)
    calls_then_makes(flow)
    to_the_reply(flow)
    flow.step()
    flow.stages[Stage.MAKE].script = lambda given: made(candidate=other)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert MADE_IN_A_MADE_ROUND in step.reason
    assert [entry.candidate for entry in flow.of(Made)] == [CANDIDATE]


@pytest.mark.parametrize("stage", [Stage.DECIDE, Stage.VERIFY])
def test_made_at_another_stage_records_nothing_and_names_its_reason(flow, stage):
    flow.run_to(stage)
    flow.stages[stage].script = lambda given: made()
    kept = len(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert NOT_MAKE in step.reason
    assert len(flow.record.kept) == kept


def test_the_reply_made_rests_on_stays_in_the_record(flow):
    calls_then_makes(flow)
    to_the_reply(flow)
    flow.step()
    assert [entry.name for entry in flow.of(Called) if entry.stage is Stage.MAKE] == [WRITE]
    assert [entry.name for entry in flow.of(Replied) if entry.stage is Stage.MAKE] == [WRITE]
