"""Rule 28, a cancel's part: a cancel is only added, and nothing after it changes the record."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, ConflictError
from sds.orchestrator.stages import Stage


def cancelled(flow, stage=Stage.MAKE):
    return Cancelled(work=flow.work, stage=stage, round=1, by=flow.client, at=flow.now)


def test_rule_28_the_same_cancel_again_adds_nothing(flow):
    flow.run_to(Stage.MAKE)
    flow.record.add(cancelled(flow))
    before = list(flow.record.kept)
    flow.record.add(replace(cancelled(flow), at=flow.now.replace(year=2027)))
    assert flow.record.kept == before


def test_rule_28_a_cancel_by_someone_else_in_the_same_place_is_refused(flow):
    flow.run_to(Stage.MAKE)
    flow.record.add(cancelled(flow))
    other = Actor(ActorKind.PERSON_AT_THE_CLIENT, "another login")
    with pytest.raises(ConflictError):
        flow.record.add(replace(cancelled(flow), by=other))


def test_rule_28_a_cancel_is_keyed_by_where_the_work_stands_with_no_name(flow):
    entry = cancelled(flow, Stage.VERIFY)
    assert (entry.key.stage, entry.key.round, entry.key.name) == (Stage.VERIFY, 1, "")


def test_rule_28_stepping_cancelled_work_adds_nothing_and_removes_nothing(flow):
    flow.run_to(Stage.DECIDE)
    flow.record.add(cancelled(flow, Stage.DECIDE))
    before = list(flow.record.kept)
    assert flow.step().kind is StepKind.CANCELLED
    assert flow.record.kept == before
