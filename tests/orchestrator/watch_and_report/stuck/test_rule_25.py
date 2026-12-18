"""Rule 25 on the conveyor, for stuck work the Warden closed at Watch and report: the only deletes
are of the round branches the work's record names, each named in its call before it's deleted, and
the ended work asks none of the rollback's calls: not the rollback, its head read, its deploy, or
its read."""

import pytest

from sds.intake.answers import STORED
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Replied
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.orchestrator.watch_and_report.conftest import COMMIT
from tests.orchestrator.watch_and_report.stuck.conftest import WAYS, close, stuck_on_the

ROLLBACKS = (REVERT, REVERT_HEAD, REVERT_DEPLOY, REVERT_READ)


@pytest.mark.parametrize("way", WAYS)
def test_rule_25_the_close_deletes_only_the_round_branch_the_record_names_named_first(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    assert close(watching) == STORED
    assert watching.run().kind is StepKind.FINISHED
    branch = round_branch(flow.work_name(), 1)

    deletes = [
        entry
        for entry in watching.calls()
        if isinstance(entry.call, ModuleCall) and entry.call.may_delete
    ]

    [delete] = deletes
    assert isinstance(delete.call, ModuleCall)
    assert (delete.call.name, delete.call.may_delete) == (
        asked_to_delete(branch, COMMIT),
        (branch,),
    )
    [reply] = [entry for entry in flow.of(Replied) if entry.call_name == delete.call.name]
    assert flow.record.kept.index(delete) < flow.record.kept.index(reply)
    assert reply.reply.deleted == (branch,)


@pytest.mark.parametrize("way", WAYS)
def test_rule_25_the_ended_work_asks_none_of_the_rollbacks_calls(way):
    """Every delete had its answer before the work was stuck, so nothing at all is asked."""
    watching, _ = stuck_on_the(way)
    stations = (watching.github, watching.landlord, watching.running, watching.healthy)
    asked = len(watching.calls())
    placed = [len(station.placed) for station in stations]
    assert close(watching) == STORED

    assert watching.run().kind is StepKind.FINISHED

    after = watching.calls()[asked:]
    assert not [entry for entry in after if entry.call.name.startswith(ROLLBACKS)]
    assert after == []
    assert [len(station.placed) for station in stations] == placed
