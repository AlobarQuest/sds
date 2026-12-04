"""Rule 21 at Decide, for work that came in because something happened: the stage gives back the
same for the same given, and running a step again adds nothing twice."""

import pytest

from sds.decide.stage import DecideStage
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Answered, Called, StageLine
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import given_to_a_stage
from sds.orchestrator.stages import Stage
from tests.orchestrator.decide.conftest import (
    KINDS,
    OTHER_KIND,
    THE_MEMBER,
    Reads,
    directive,
    known,
)


@pytest.mark.parametrize("covering", [KINDS - {OTHER_KIND}, {OTHER_KIND}])
def test_rule_21_the_stage_gives_back_the_same_for_the_same_given(happening, covering):
    reads = Reads((THE_MEMBER, known([directive(kind) for kind in covering])))
    flow = happening.to_decide(reads)
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)
    stage = DecideStage(kinds=KINDS, reads=reads)
    assert stage.run(given) == stage.run(given)


def test_rule_21_a_covered_step_run_again_adds_no_second_line(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive()]))))
    flow.step()
    kept = list(flow.record.kept)
    for entry in kept:
        flow.record.add(entry)
    assert flow.record.kept == kept
    assert flow.step().kind is StepKind.MOVED
    assert len([e for e in flow.of(StageLine) if e.stage is Stage.DECIDE]) == 1


def test_rule_21_an_uncovered_step_run_again_makes_no_second_call(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive(OTHER_KIND)]))))
    flow.step()
    for _ in range(3):
        assert flow.step().kind is StepKind.WAITING
    assert len([e for e in flow.of(Called) if e.stage is Stage.DECIDE]) == 1


@pytest.mark.parametrize("said", Answer)
def test_rule_21_a_step_after_the_clients_answer_run_again_adds_nothing_twice(happening, said):
    flow = happening.to_the_call()
    happening.answer(said)
    flow.step()
    kept = list(flow.record.kept)
    for entry in kept:
        flow.record.add(entry)
    assert flow.record.kept == kept
    assert flow.step().kind is StepKind.MOVED
    assert len([e for e in flow.of(StageLine) if e.stage is Stage.DECIDE]) == 1
    assert len(flow.of(Answered)) == 1
