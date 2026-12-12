"""Whether the record takes the client's cancel (HQ decision D-156): a cancel at Watch and report is
taken only for held work, in the round of a kept `Held` there with no kept `Lifted` in that round. A
cancel at an earlier stage isn't this check's to refuse."""

import pytest

from sds.orchestrator.entries import Cancelled, Held, Lifted
from sds.orchestrator.stages import Stage
from sds.record.cancelled_check import NOT_HELD, refusal_of_cancelled
from sds.record.samples import CLIENT, INSTANCE, NOON, WARDEN

WORK = "work-1"
WATCH = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "at": NOON}


def held(round=1, work=WORK):
    return Held(**{**WATCH, "work": work}, round=round, by=INSTANCE, commit="3" * 40)


def lifted(round=1):
    return Lifted(**WATCH, round=round, by=WARDEN)


def cancel(round=1, stage=Stage.WATCH_AND_REPORT):
    return Cancelled(work=WORK, stage=stage, round=round, by=CLIENT, at=NOON)


def test_a_cancel_of_held_work_in_its_held_round_is_taken():
    assert refusal_of_cancelled((held(),), cancel()) is None


def test_a_cancel_from_a_second_hold_is_taken():
    assert refusal_of_cancelled((held(), lifted(), held(2)), cancel(2)) is None


@pytest.mark.parametrize(
    "kept",
    [(), (held(2),), (held(), lifted()), (held(work="work-2"),)],
    ids=["not held", "held in another round", "held and lifted", "another work held"],
)
def test_a_cancel_at_watch_and_report_otherwise_is_refused(kept):
    assert refusal_of_cancelled(kept, cancel()) == NOT_HELD


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.MAKE, Stage.VERIFY])
def test_a_cancel_before_release_isnt_refused_here(stage):
    assert refusal_of_cancelled((), cancel(stage=stage)) is None
