"""Records SDS's own stages don't write, seeded entry by entry, where `next_move` refuses before the
client's acceptance: the path gives couldn't check with `next_move`'s message, and adds nothing
(build qualities 1 and 2). And the answer when the record loses the work after the add.
"""

import pytest

from sds.intake.answers import STORED, Taken
from tests.orchestrator.accepting.conftest import MESSAGES
from tests.release.acceptance.conftest import UNJUDGED, seed


def test_a_seeded_record_that_waits_takes_the_acceptance(flow, accept):
    """The control: the seed itself is a record the client may answer."""
    seed(flow, {})
    assert accept() == STORED


@pytest.mark.parametrize("case", UNJUDGED, ids=UNJUDGED.keys())
def test_a_record_sds_cant_judge_is_couldnt_check_and_adds_nothing(flow, accept, case):
    seed(flow, UNJUDGED[case])
    before = len(flow.record.kept)
    found = accept()
    assert (found.taken, found.reason) == (Taken.COULDNT_CHECK, MESSAGES[case])
    assert len(flow.record.kept) == before


class LosesTheWork:
    """Reads the record until an add, which keeps nothing; after it, no entry names the work."""

    def __init__(self, record):
        self.record = record
        self.added = False

    def entries(self, work):
        return () if self.added else self.record.entries(work)

    def add(self, _entry):
        self.added = True


def test_a_record_that_loses_the_work_after_the_add_is_named_with_fixed_words(waiting, accept):
    found = accept(record=LosesTheWork(waiting.record))
    assert found.taken is Taken.COULDNT_CHECK
    assert found.reason == (
        "after the acceptance was sent to the record, the record held no entry for the work"
    )
