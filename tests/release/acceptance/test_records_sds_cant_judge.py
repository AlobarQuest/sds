"""Records SDS's own stages don't write, seeded entry by entry, where `next_move` refuses before the
client's acceptance: the path gives couldn't check with `next_move`'s message, and adds nothing
(build qualities 1 and 2). And the answer when the record loses the work after the add.

`seed` is read by the read route's test of the same records, so both judge the same entries.
"""

import pytest

from sds.intake.answers import STORED, Taken
from sds.orchestrator.entries import Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.stages import Stage

ASKED = (DOOR.said(Door.SOMEONE_ASKED),)
APPROVED = (APPROVED_BY.said(Approval.THE_CLIENT),)
# Each stage up to Verify, in round 1: its outcome and facts, or None for no line.
WAITS = {
    Stage.INTAKE: (Outcome.DONE, ASKED),
    Stage.PROPOSE: (Outcome.DONE, ()),
    Stage.DECIDE: (Outcome.DONE, APPROVED),
    Stage.MAKE: (Outcome.DONE, ()),
    Stage.VERIFY: (Outcome.DONE, ()),
}
# Each case, as the stages it changes, and `next_move`'s message for it.
UNJUDGED = {
    "no done line at Decide": (
        {Stage.DECIDE: None},
        "Verify was reached without a done line at Decide",
    ),
    "a candidate and nothing checked": (
        {Stage.VERIFY: (Outcome.NOTHING_NEEDED, ())},
        "Make made a candidate and Verify checked nothing",
    ),
    "approval unread": (
        {Stage.DECIDE: (Outcome.DONE, ())},
        f"Decide's {APPROVED_BY.name} couldn't be read",
    ),
}


def seed(flow, changed):
    """Add a move to each stage up to Verify, and each stage's line, as `changed` alters them."""
    at = {"work": flow.work, "round": 1, "by": flow.instance, "at": flow.now}
    for stage, said in (WAITS | changed).items():
        flow.record.add(Moved(stage=stage, **at))
        if said is not None:
            outcome, facts = said
            flow.record.add(
                StageLine(stage=stage, outcome=outcome, line="a line", facts=facts, **at)
            )


def test_a_seeded_record_that_waits_takes_the_acceptance(flow, accept):
    """The control: the seed itself is a record the client may answer."""
    seed(flow, {})
    assert accept() == STORED


@pytest.mark.parametrize("case", UNJUDGED, ids=UNJUDGED.keys())
def test_a_record_sds_cant_judge_is_couldnt_check_and_adds_nothing(flow, accept, case):
    changed, message = UNJUDGED[case]
    seed(flow, changed)
    before = len(flow.record.kept)
    found = accept()
    assert (found.taken, found.reason) == (Taken.COULDNT_CHECK, message)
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
