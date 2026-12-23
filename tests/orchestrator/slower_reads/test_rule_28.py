"""Rule 28 for a read that waits past Watch and report's time limit: a reply that says what the last
one said adds nothing to the record, and one that says something else is added."""

from datetime import timedelta

from sds.orchestrator.entries import Called, Replied
from tests.orchestrator.slower_reads.conftest import LIMIT, Waiting
from tests.orchestrator.watch_and_report.conftest import EARLIER_COMMIT


def test_rule_28_the_same_answer_again_past_the_limit_adds_nothing():
    waiting = Waiting().past_its_limit()
    kept = list(waiting.flow.record.kept)
    waiting.passes(timedelta(hours=6))
    assert waiting.read_at
    assert waiting.flow.record.kept == kept


def test_rule_28_a_different_answer_is_added_once_and_the_next_read_is_asked():
    waiting = Waiting().past_its_limit()
    kept = list(waiting.flow.record.kept)
    waiting.reports = EARLIER_COMMIT
    waiting.passes(timedelta(hours=6))
    replied, called = waiting.flow.record.kept[len(kept) :]
    assert (type(replied), type(called)) == (Replied, Called)
    assert EARLIER_COMMIT in replied.reply.data


def test_rule_28_within_the_limit_every_answer_is_added():
    waiting = Waiting()
    waiting.passes(LIMIT - timedelta(minutes=1))
    replies = [entry for entry in waiting.flow.of(Replied) if entry.name.startswith("the commit")]
    # Release's own read, then each of Watch and report's.
    assert len(replies) == 1 + len(waiting.read_at) > 10
