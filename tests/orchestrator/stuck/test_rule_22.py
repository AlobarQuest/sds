"""Rule 22, for stuck work: a model can't write the entry, and the entry holds nothing a reply said.
It names the reply that holds the refusal, and the reply stays that refusal's one home."""

from dataclasses import fields

import pytest

from sds.orchestrator.entries import Entry, Stuck
from tests.orchestrator.stuck.conftest import REFUSAL, stuck_entry


def test_rule_22_a_model_cant_write_it(flow):
    with pytest.raises(ValueError, match="can't be by a model"):
        stuck_entry(flow, by=flow.model_actor)


def test_rule_22_the_entry_holds_a_call_name_and_nothing_a_reply_said(flow, stuck):
    own = {field.name for field in fields(Stuck)} - {field.name for field in fields(Entry)}
    assert own == {"call_name"}
    entry = stuck()
    assert REFUSAL not in repr(entry)
    assert REFUSAL not in entry.said
