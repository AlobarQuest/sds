"""Rule 9 on the conveyor, through the Warden's retry path: the retried rollback asks the step it
was stuck on again, and every step after it, and never the health read after the release, so the
failed check stands (D-158). Before the app is back, what it runs is read again before anything is
deployed (D-162); once it's back, nothing is deployed again."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held
from sds.watch_and_report.app_back import (
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
)
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.orchestrator.watch_and_report.conftest import deletes
from tests.orchestrator.watch_and_report.stuck.conftest import (
    BEFORE_THE_HOLD,
    WAYS,
    goes_on,
    stuck_on_the,
    wardens_retry,
)
from tests.watch_and_report.stuck.conftest import after_retry

ASKED_AGAIN = {
    "another commit": (RUNNING, ROLLBACK_DEPLOY, ROLLBACK_READ, ROLLBACK_HEALTH, REVERT),
    "deploy": (RUNNING, ROLLBACK_DEPLOY, ROLLBACK_READ, ROLLBACK_HEALTH, REVERT),
    "health": (ROLLBACK_HEALTH, REVERT),
    "revert": (REVERT,),
    "checks": (),
}


@pytest.mark.parametrize("way", WAYS)
def test_rule_9_the_retried_rollback_goes_on_to_its_end(way):
    watching, _ = stuck_on_the(way)
    before = len(watching.calls())
    deploys = len(watching.asked_of(SECRET_STORE))
    goes_on(watching)

    assert wardens_retry(watching) == STORED
    if way in BEFORE_THE_HOLD:
        assert watching.run().kind is StepKind.CHANGE_HELD
    assert watching.run().kind is StepKind.CHANGE_HELD

    names = [entry.call.name for entry in watching.calls()[before:] if not deletes(entry)]
    steps = (PUT,) if way == "put" else (*ASKED_AGAIN[way], CHECKS, PUT)
    assert names == [after_retry(name, 1) for name in steps]
    assert after_retry(HEALTH, 1) not in names
    assert len(watching.asked_of(SECRET_STORE)) - deploys == (way in BEFORE_THE_HOLD)
    assert len(watching.flow.of(Held)) == 1
