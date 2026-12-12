"""Rule 9 on the conveyor, through the Warden's retry path: after a retry of a refused rollback, the
rollback is asked again and the health address isn't read again, so the failed health check stands
(D-158); after a retry of a moved head or a refused deploy, the revert isn't written again, and the
head is read again before the deploy is asked again (D-162)."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.orchestrator.watch_and_report.stuck.conftest import stuck_on_the, wardens_retry
from tests.watch_and_report.stuck.conftest import after_retry


def retried(way):
    """Work stuck the `way` named, retried through the Warden's path, and stepped to its hold, with
    the calls asked and the health reads asked before the retry."""
    watching, _ = stuck_on_the(way)
    before = len(watching.calls())
    healths = len(watching.healths_asked())
    assert wardens_retry(watching) == STORED
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching, [entry.call.name for entry in watching.calls()[before:]], healths


def test_rule_9_after_a_retry_of_a_refused_rollback_it_is_asked_again_and_health_isnt_read():
    watching, names, healths = retried("revert")

    assert names == [
        after_retry(name, 1) for name in (REVERT, REVERT_HEAD, REVERT_DEPLOY, REVERT_READ)
    ]
    assert len(watching.reverts_asked()) == 2
    assert len(watching.healths_asked()) == healths


def test_rule_9_after_a_retry_of_a_moved_head_the_revert_isnt_written_again():
    watching, names, healths = retried("head")

    assert names == [after_retry(name, 1) for name in (REVERT_HEAD, REVERT_DEPLOY, REVERT_READ)]
    assert len(watching.reverts_asked()) == 1
    assert len(watching.healths_asked()) == healths


def test_rule_9_after_a_retry_of_a_refused_deploy_the_head_is_read_again_then_the_deploy():
    watching, names, healths = retried("deploy")

    assert names == [after_retry(name, 1) for name in (REVERT_HEAD, REVERT_DEPLOY, REVERT_READ)]
    assert len(watching.reverts_asked()) == 1
    assert len(watching.healths_asked()) == healths
