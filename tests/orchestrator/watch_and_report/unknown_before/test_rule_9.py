"""Rule 9 and D-157 A on the conveyor: when the app failed its health check after the release and
SDS can't say whether it was failing before the merge, SDS doesn't roll back. The work waits at
Watch and report with nothing reverted or held. The Warden's retry asks for the rollback: the
revert is written, deployed, and checked, and the work is held (rule 36), with the health address
read once in all, so the failed check stands (D-110). A refused revert, or a refused deploy of it,
after the retry is stuck as D-158 and D-162 say."""

import pytest

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.intake.answers import STORED
from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Held, Stuck
from sds.watch_and_report.health_after import HealthFailedError
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.orchestrator.watch_and_report.stuck.conftest import wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import failing, past
from tests.watch_and_report.conftest import DEPLOY_REFUSED, MARKER, REVERT_COMMIT, refused


def retried():
    """Unknown-before work, retried by the Warden past Watch and report's limit."""
    watching = failing()
    watching.flow.now = past(watching)
    assert wardens_retry(watching) == STORED
    return watching


def test_rule_9_before_the_retry_nothing_is_reverted_or_held():
    watching = failing()
    flow = watching.flow
    kept = list(flow.record.kept)

    for _ in range(2):
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is HealthFailedError
        assert raised.value.__cause__.failing_before is None

    assert flow.record.kept == kept
    assert watching.reverts_asked() == []
    assert flow.of(Held) == []


def test_rule_9_after_the_wardens_retry_the_revert_is_written_deployed_checked_and_held():
    watching = retried()

    assert watching.run().kind is StepKind.CHANGE_HELD

    names = [entry.call.name for entry in watching.calls()]
    assert names[-4:] == [REVERT, REVERT_HEAD, REVERT_DEPLOY, REVERT_READ]
    [deploy] = watching.asked_of(SECRET_STORE)
    assert deploy.call.ask == deploy_call.ask("app-a-web", REVERT_COMMIT)
    [hold] = watching.flow.of(Held)
    assert hold.commit == REVERT_COMMIT
    assert len(watching.healths_asked()) == 1
    assert len(watching.healthy.placed) == 2


def test_rule_9_a_refused_revert_after_the_retry_is_stuck_on_it():
    watching = retried()
    watching.reverts = [refused(Why.GITHUB, githubs_reason=MARKER)]

    assert watching.run().kind is StepKind.STUCK

    [stuck] = watching.flow.of(Stuck)
    assert stuck.call_name == REVERT
    assert watching.flow.of(Held) == []
    assert len(watching.healths_asked()) == 1


def test_rule_9_a_refused_deploy_of_the_revert_after_the_retry_is_stuck_on_it():
    watching = retried()
    watching.deploys = [DEPLOY_REFUSED]

    assert watching.run().kind is StepKind.STUCK

    [stuck] = watching.flow.of(Stuck)
    assert stuck.call_name == REVERT_DEPLOY
    assert watching.flow.of(Held) == []
    assert len(watching.healths_asked()) == 1
