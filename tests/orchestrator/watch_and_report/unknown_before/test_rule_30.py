"""Rule 30 and D-157 A on the conveyor: the failed health read the Warden's retry answers is read
from the record strictly, against the address its own call asked. A reply about another address
isn't a failed read, so the retry is refused."""

import pytest

from sds.intake.answers import Refusal, Taken
from sds.orchestrator.entries import Retried
from sds.orchestrator.retrying import CantRetry
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.orchestrator.watch_and_report.stuck.conftest import wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import past, to_the_failed_read
from tests.watch_and_report.conftest import COULDNT, FAILED, health_reply


@pytest.mark.parametrize(
    "reply",
    [
        lambda by: health_reply(FAILED, host="other.example.com", by=by),
        lambda by: health_reply(FAILED, path="/elsewhere", by=by),
    ],
)
def test_rule_30_a_retry_on_a_health_reply_about_another_address_is_refused(reply):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT]
    answers = iter([COULDNT])

    def health_station(placed):
        before = next(answers, None)
        if before is not None:
            return health_reply(before)
        return reply(watching.flow.module_actor)

    watching.healthy.script = health_station
    to_the_failed_read(watching)
    watching.flow.now = past(watching)

    answer = wardens_retry(watching)

    assert answer.taken is Taken.REFUSED
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {CantRetry.NOT_STUCK_OR_WAITING.value}"
    assert watching.flow.of(Retried) == []
