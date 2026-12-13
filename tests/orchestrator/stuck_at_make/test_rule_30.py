"""Rule 30, for work stuck at Make (D-165): the reply a stuck entry names comes from outside SDS, so
the stuck entry is taken only when its reply is in the record at its work, stage, and round, and it
names that reply without using what it said."""

import pytest

from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedStuckError
from tests.orchestrator.stuck_at_make.conftest import INSTALL, REFUSAL, add_reply, stuck_entry
from tests.orchestrator.stuck_at_watch.conftest import add_refusal as add_watch_refusal


def test_rule_30_a_stuck_entry_naming_a_reply_at_another_stage_is_refused(flow):
    flow.run_to(Stage.MAKE)
    add_watch_refusal(flow, INSTALL)
    kept = list(flow.record.kept)
    with pytest.raises(RefusedStuckError):
        flow.record.add(stuck_entry(flow))
    assert flow.record.kept == kept


def test_rule_30_a_stuck_entry_naming_its_reply_is_taken_and_holds_none_of_it(flow):
    flow.run_to(Stage.MAKE)
    add_reply(flow)
    entry = stuck_entry(flow)
    flow.record.add(entry)
    assert flow.record.kept[-1] == entry
    assert REFUSAL not in entry.said
