"""Rule 28, for work that came to the Warden: the entry is only ever added. Adding it again adds
nothing, and another case or caller in the same place is refused, leaving what's kept as it was."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden, ConflictError


def test_rule_28_the_same_entry_again_adds_nothing(flow, came):
    entry = came()
    kept = list(flow.record.kept)
    flow.record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    assert flow.record.kept == kept


OTHERS = {
    "another case": lambda flow: {"case": CaseForTheWarden.TOO_BIG},
    "a module": lambda flow: {"by": flow.module_actor},
    "another model": lambda flow: {"by": Actor(ActorKind.MODEL, "model-2")},
}


@pytest.mark.parametrize("other", OTHERS)
def test_rule_28_another_in_the_same_place_is_a_conflict(flow, came, other):
    entry = came()
    kept = list(flow.record.kept)
    with pytest.raises(ConflictError):
        flow.record.add(replace(entry, **OTHERS[other](flow)))
    assert flow.record.kept == kept


def test_rule_28_its_key_is_the_work_and_where_it_stands(flow, came):
    entry = came()
    assert (entry.key.kind, entry.key.stage, entry.key.round, entry.key.name) == (
        CameToTheWarden.__name__,
        entry.stage,
        1,
        "",
    )
