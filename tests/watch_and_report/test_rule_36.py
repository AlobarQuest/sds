"""Rule 36: a rolled-back change is held. Nothing in Watch and report's rollback asks Release or
Make again: whatever the rollback answers, the stage gives back no move to an earlier stage, only
its call or an error by name."""

import pytest

from sds.modules.github.revert_answers import Why
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.revert import REVERT, RevertRefusedError, RevertWrittenError
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    NOT_REVERTED,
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


def test_rule_36_every_call_before_the_rollbacks_answer_is_the_rollback_itself():
    at = revert_due()
    for number in range(1, TRIES + 1):
        returned = at.run()
        assert returned.outcome is Outcome.CALL
        assert called(returned).name == try_name(REVERT, number)
        at.reply(called(returned).name, revert_reply(NOT_REVERTED))
