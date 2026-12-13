"""Rule 23, for work stuck or waiting at Make (D-165): the stuck entry, and every refusal of it, of
the Warden's retry, or of the retry's act, holds nothing a reply at Make said, so a secret in the
reply goes no further."""

import pytest

from sds.intake.answers import Taken
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedRetriedError, RefusedStuckError
from tests.orchestrator.stuck_at_make.conftest import (
    REFUSAL,
    add_reply,
    retried_entry,
    stuck_entry,
)

CALL = "a-call-name-of-its-own"
WORDS = "made-up-words-the-install-reply-said"


def test_rule_23_the_stuck_entry_says_its_stage_and_call_and_not_the_reply(flow, stuck):
    entry = stuck()
    assert entry.said == "stuck at Make; why is in the record, in the reply to the call install"


def test_rule_23_the_stuck_entry_holds_none_of_the_replys_words(flow):
    flow.run_to(Stage.MAKE)
    add_reply(flow, CALL, words=WORDS)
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


def test_rule_23_a_refused_retry_of_waiting_work_says_none_of_the_reply(flow, waiting, retry):
    waiting()
    assert retry().taken is Taken.STORED
    refused = retry()
    assert refused.taken is Taken.REFUSED
    assert REFUSAL not in refused.reason
