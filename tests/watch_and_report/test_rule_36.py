"""Rule 36: a rolled-back change is held. Nothing in Watch and report's rollback asks Release or
Make again: whatever the rollback answers, the stage gives back only its call or an error by name,
and on the conveyor the work gets no move and no line after it."""

import pytest

from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import REVERT, RevertRefusedError, RevertWrittenError
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    FAILED,
    PASSED,
    WRITTEN,
    called,
    refused,
    revert_due,
    revert_reply,
)


@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        (WRITTEN, RevertWrittenError),
        (ALREADY_REVERTED, RevertWrittenError),
        *((refused(why), RevertRefusedError) for why in Why),
    ],
    ids=["done", "already there", *(why.name for why in Why)],
)
def test_rule_36_after_the_rollback_the_stage_gives_no_line_and_no_call(answer, kind):
    at = revert_due()
    assert called(at.run()).name == REVERT

    at.reply(REVERT, revert_reply(answer)).raised(kind)


@pytest.mark.parametrize(
    "answer", [WRITTEN, refused(Why.BRANCH_MOVED), None], ids=["done", "refused", "no reply"]
)
def test_rule_36_on_the_conveyor_the_rollback_adds_no_move_and_no_line(answer):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths, watching.reverts = [COMMIT], [PASSED, FAILED], [answer]
    flow = watching.run_to_watch_and_report()
    moves = list(flow.of(Moved))

    for _ in range(12):
        try:
            flow.step()
        except StageRaisedError:
            break

    assert len(watching.reverts_asked()) == 1
    assert flow.of(Moved) == moves
    assert moves[-1].stage is Stage.WATCH_AND_REPORT
    assert watching.lines() == []
