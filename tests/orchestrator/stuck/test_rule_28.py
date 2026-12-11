"""Rule 28, for stuck work: the entry is only ever added. The same entry again adds nothing, another
under the same call name is refused, and one under a new call name in the same round is added. A
retry that names neither a stuck entry nor a Release reply in its place is refused, and adds nothing
(HQ decisions D-127, D-144, D-145)."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import ConflictError, Stuck
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedRetriedError
from tests.orchestrator.stuck.conftest import add_refusal, retried_entry, stuck_entry


def test_rule_28_the_same_entry_again_adds_nothing(flow, stuck):
    entry = stuck()
    kept = list(flow.record.kept)
    flow.record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    assert flow.record.kept == kept


def test_rule_28_another_under_the_same_call_name_is_a_conflict(flow, stuck):
    entry = stuck()
    kept = list(flow.record.kept)
    with pytest.raises(ConflictError):
        flow.record.add(replace(entry, by=Actor(ActorKind.INSTANCE, "instance-2")))
    assert flow.record.kept == kept


def test_rule_28_a_later_refusal_under_a_new_call_name_is_added(flow, stuck):
    first = stuck()
    add_refusal(flow, "merge again")
    second = stuck_entry(flow, "merge again")
    flow.record.add(second)
    assert flow.of(Stuck) == [first, second]


def test_rule_28_its_key_is_the_work_where_it_stands_and_the_call_name(flow, stuck):
    entry = stuck()
    assert (entry.key.kind, entry.key.stage, entry.key.round, entry.key.name) == (
        Stuck.__name__,
        entry.stage,
        1,
        "merge",
    )


def test_rule_28_a_retry_naming_neither_a_stuck_entry_nor_a_release_reply_is_refused(flow):
    flow.run_to(Stage.RELEASE)
    add_refusal(flow)
    kept = list(flow.record.kept)
    with pytest.raises(RefusedRetriedError):
        flow.record.add(retried_entry(flow, "another-call"))
    assert flow.record.kept == kept


def test_rule_28_the_same_retry_again_adds_nothing(flow, stuck):
    stuck()
    entry = retried_entry(flow)
    flow.record.add(entry)
    kept = list(flow.record.kept)
    flow.record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    assert flow.record.kept == kept
