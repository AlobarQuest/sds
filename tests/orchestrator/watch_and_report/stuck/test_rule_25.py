"""Rule 25 on the conveyor, for stuck work the Warden closed at Watch and report: the ended work
asks none of the rollback's calls, and its only deletes are of the branches the work's record names,
each named in its call before it's deleted: the round branch, and the rollback's once it was
written."""

import pytest

from sds.intake.answers import STORED
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import revert_branch, round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Replied
from tests.orchestrator.watch_and_report.conftest import COMMIT
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    WAYS,
    close,
    lift,
    stuck_on_the,
)
from tests.watch_and_report.conftest import REVERT_COMMIT


@pytest.mark.parametrize("way", WAYS)
def test_rule_25_the_ended_work_deletes_only_the_branches_the_record_names_named_first(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    asked = len(watching.calls())
    assert close(watching) == STORED
    if way in AFTER_THE_HOLD:
        lift(watching)

    assert watching.run().kind is StepKind.FINISHED

    after = [entry.call.name for entry in watching.calls()[asked:]]
    of_the_revert = asked_to_delete(revert_branch(flow.work_name(), 1), REVERT_COMMIT)
    assert after == ([of_the_revert] if way in ("checks", "put") else [])
    asks: list[tuple[Called, ModuleCall]] = [
        (entry, entry.call)
        for entry in watching.calls()
        if isinstance(entry.call, ModuleCall) and entry.call.may_delete
    ]
    of_the_round = asked_to_delete(round_branch(flow.work_name(), 1), COMMIT)
    assert [call.name for _, call in asks] == [of_the_round, *after]
    for delete, call in asks:
        [reply] = [entry for entry in flow.of(Replied) if entry.call_name == call.name]
        assert flow.record.kept.index(delete) < flow.record.kept.index(reply)
        assert reply.reply.deleted == call.may_delete
