"""Rule 9: a change that breaks the app never successfully rolled out. A health read that fails
after the release never gives Watch and report's done line, whatever the app's health was before
the merge and whatever the rollback answers, and neither does one that couldn't be checked."""

import pytest

from sds.modules.github.revert_answers import Why
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.revert import REVERT, RevertRefusedError, RevertWrittenError
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    COULDNT,
    FAILED,
    NOT_REVERTED,
    WRITTEN,
    called,
    health_due,
    health_reply,
    refused,
    revert_due,
    revert_reply,
)


@pytest.mark.parametrize("before", [FAILED, COULDNT, None])
def test_rule_9_a_failed_health_read_never_gives_a_done_line(before):
    health_due(before).reply(HEALTH, health_reply(FAILED)).raised(HealthFailedError)


@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        (WRITTEN, RevertWrittenError),
        (ALREADY_REVERTED, RevertWrittenError),
        (refused(Why.BRANCH_MOVED), RevertRefusedError),
    ],
    ids=["done", "already there", "refused"],
)
def test_rule_9_a_failed_health_read_that_asks_the_rollback_never_gives_a_done_line(answer, kind):
    at = revert_due()
    assert called(at.run()).name == REVERT

    at.reply(REVERT, revert_reply(answer)).raised(kind)


def test_rule_9_a_rollback_that_couldnt_be_checked_never_gives_a_done_line():
    at = revert_due()
    for number in range(1, TRIES + 1):
        assert at.run().outcome is Outcome.CALL
        at.reply(try_name(REVERT, number), revert_reply(NOT_REVERTED))

    at.raised(CouldntCheckError)


def test_rule_9_a_health_read_that_couldnt_be_checked_never_gives_a_done_line():
    at = health_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(HEALTH, number), health_reply(COULDNT))

    at.raised(CouldntCheckError)
