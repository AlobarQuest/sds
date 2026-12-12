"""Rule 23, for work stuck at Watch and report: the stuck entry, and every refusal of it or of the
Warden's retry, holds nothing the revert's reply said, so a secret in the reply goes no further."""

import pytest

from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedRetriedError, RefusedStuckError
from tests.orchestrator.stuck_at_watch.conftest import (
    add_refusal,
    retried_entry,
    stuck_entry,
)

CALL = "a-call-name-of-its-own"
WORDS = "made-up-words-the-revert-reply-said"


def test_rule_23_the_stuck_entry_says_its_stage_and_call_and_not_the_reply(flow, stuck):
    entry = stuck()
    assert entry.said == (
        "stuck at Watch and report; why is in the record, in the reply to the call revert"
    )


def test_rule_23_the_stuck_entry_holds_none_of_the_replys_words(flow):
    flow.run_to(Stage.WATCH_AND_REPORT)
    add_refusal(flow, CALL, words=WORDS)
    entry = stuck_entry(flow, CALL)
    flow.record.add(entry)
    assert WORDS not in repr(entry)
    assert WORDS not in entry.said


def test_rule_23_the_refusal_of_a_stuck_entry_naming_no_reply_repeats_nothing(flow):
    with pytest.raises(RefusedStuckError) as refused:
        flow.record.add(stuck_entry(flow, CALL))
    assert CALL not in str(refused.value)


def test_rule_23_the_refusal_of_a_retry_naming_nothing_repeats_nothing(flow):
    with pytest.raises(RefusedRetriedError) as refused:
        flow.record.add(retried_entry(flow, CALL))
    assert CALL not in str(refused.value)
