"""Rule 28, for held work: the record only grows. The `Held` entry is only added, the same one
again adds nothing, another in its place is a conflict, and no later step removes it."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import ConflictError, Held
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def held_flow():
    """Work held at Watch and report, and its flow."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, REVERT_COMMIT], [PASSED, FAILED]
    watching.run_to_watch_and_report()
    before = list(watching.flow.record.kept)
    watching.run()
    return watching.flow, before


def test_rule_28_holding_the_work_only_adds():
    flow, before = held_flow()
    assert flow.record.kept[: len(before)] == before
    assert len(flow.of(Held)) == 1


def test_rule_28_later_steps_remove_nothing_and_add_nothing():
    flow, _ = held_flow()
    kept = list(flow.record.kept)
    for _ in range(5):
        flow.step()
    assert flow.record.kept == kept
    assert len(flow.of(Held)) == 1


def test_rule_28_the_same_entry_again_adds_nothing():
    flow, _ = held_flow()
    [entry] = flow.of(Held)
    kept = list(flow.record.kept)
    flow.record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    assert flow.record.kept == kept


def test_rule_28_another_in_its_place_is_a_conflict():
    flow, _ = held_flow()
    [entry] = flow.of(Held)
    kept = list(flow.record.kept)
    with pytest.raises(ConflictError):
        flow.record.add(replace(entry, by=Actor(ActorKind.INSTANCE, "instance-2")))
    with pytest.raises(ConflictError):
        flow.record.add(replace(entry, commit="9" * 40))
    assert flow.record.kept == kept


def test_rule_28_its_key_is_the_work_where_it_stands_with_no_name():
    flow, _ = held_flow()
    [entry] = flow.of(Held)
    assert (entry.key.kind, entry.key.stage, entry.key.round, entry.key.name) == (
        "Held",
        entry.stage,
        1,
        "",
    )
