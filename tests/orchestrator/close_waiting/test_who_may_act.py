"""D-152 on the conveyor: the Warden may close work waiting at Watch and report past its time limit,
and not work there within it. A retry of work waiting at Watch and report on the running commit is
refused by name: the Warden's retry there is for a failed health read alone (D-157 A)."""

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.closing import CantClose
from sds.orchestrator.entries import Closed, Retried
from sds.orchestrator.retrying import CantRetry
from tests.orchestrator.close_waiting.conftest import SECOND, WAITING_ON, waiting_on


@pytest.mark.parametrize("how", WAITING_ON)
def test_work_waiting_at_watch_and_report_may_be_closed(how, close):
    assert close(waiting_on(how)) == STORED


@pytest.mark.parametrize("how", WAITING_ON)
def test_work_at_watch_and_report_within_its_limit_is_refused_a_close_by_name(how, close):
    watching = waiting_on(how)
    within = watching.flow.now - SECOND
    answer = close(watching, at=within)
    assert answer.taken is Taken.REFUSED
    assert answer.reason == (
        f"{Refusal.CANT_CLOSE.value}: {CantClose.DIDNT_COME_TO_THE_WARDEN.value}"
    )
    assert watching.flow.of(Closed) == []


@pytest.mark.parametrize("how", WAITING_ON)
def test_a_retry_of_work_waiting_at_watch_and_report_is_refused_by_name(how, retry):
    watching = waiting_on(how)
    answer = retry(watching)
    assert answer.taken is Taken.REFUSED
    assert answer.reason == (f"{Refusal.CANT_RETRY.value}: {CantRetry.NOT_STUCK_OR_WAITING.value}")
    assert watching.flow.of(Retried) == []
