"""The close's account of work stuck at Watch and report: a stuck call it can't place in the
rollback's chain is refused by name, never guessed (build quality 2)."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_account import account_of
from sds.watch_and_report.revert import UnplacedStuckError
from tests.orchestrator.watch_and_report.stuck.conftest import stuck_on_the


def test_a_stuck_call_the_account_cant_place_is_refused_by_name():
    watching, _ = stuck_on_the("deploy")
    flow = watching.flow
    entries = (*flow.record.kept, replace(flow.of(Stuck)[-1], call_name="made-up call"))
    place = where_it_stands(flow.work, entries)
    assert place is not None

    with pytest.raises(UnplacedStuckError):
        account_of(place, entries)
