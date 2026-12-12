"""Rule 9: a change that breaks the app never successfully rolled out. A health read that fails
after the release never gives Watch and report's done line, whatever the app's health was before
the merge, and neither does one that couldn't be checked."""

import pytest

from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from tests.watch_and_report.conftest import COULDNT, FAILED, PASSED, health_due, health_reply


@pytest.mark.parametrize("before", [FAILED, PASSED, COULDNT, None])
def test_rule_9_a_failed_health_read_never_gives_a_done_line(before):
    health_due(before).reply(HEALTH, health_reply(FAILED)).raised(HealthFailedError)


def test_rule_9_a_health_read_that_couldnt_be_checked_never_gives_a_done_line():
    at = health_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(HEALTH, number), health_reply(COULDNT))

    at.raised(CouldntCheckError)
