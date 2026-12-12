"""Rule 11 and D-157 A: the Warden's retry of unknown-before work names the Warden the token checker
names, and the health read's call."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Retried
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import HEALTH
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.watch_and_report.stuck.conftest import wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import failing, past


def test_rule_11_the_retry_names_the_warden():
    watching = failing()
    watching.flow.now = past(watching)

    assert wardens_retry(watching) == STORED

    [retry] = watching.flow.of(Retried)
    assert (retry.by, retry.stage, retry.call_name) == (WHO_CLOSED, Stage.WATCH_AND_REPORT, HEALTH)
