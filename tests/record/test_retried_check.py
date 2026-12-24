"""Whether the record takes the Warden's retry: it names a kept stuck entry, or a kept reply at
Release or at Watch and report, at its work, round, and call name (HQ decisions D-127, D-144, D-145,
and D-157 A), or a kept stop at Watch and report, at its work, round, and name (D-153). A stop's
name names a stop alone, and the names that name a stop are the same as before replies at Watch
and report were taken."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import DraftTried, Retried, Stopped, Stuck, names_a_stop_at
from sds.orchestrator.stages import Stage
from sds.record.retried_check import NAMES_NOTHING_TO_RETRY, refusal_of_retried
from sds.record.samples import INSTANCE, MODEL, MODULE, NOON, WARDEN, called, replied

WORK = "work-1"
CALL = "write-the-candidate"


def the_call_and_reply(stage=Stage.RELEASE, round=1, name=CALL):
    call = ModuleCall(name=name, ask="?", module="module-1")
    kept = (called(WORK, call), replied(WORK, name, Reply(MODULE, "no")))
    return tuple(replace(entry, stage=stage, round=round) for entry in kept)


def retried(round=1, call_name=CALL):
    return Retried(
        work=WORK, stage=Stage.RELEASE, round=round, by=WARDEN, at=NOON, call_name=call_name
    )


def test_a_retry_naming_a_kept_reply_at_release_is_taken():
    assert refusal_of_retried(the_call_and_reply(), retried()) is None


def test_a_retry_naming_a_kept_stuck_entry_is_taken():
    stuck = Stuck(work=WORK, stage=Stage.RELEASE, round=1, by=INSTANCE, at=NOON, call_name=CALL)
    assert refusal_of_retried((*the_call_and_reply(), stuck), retried()) is None


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.RELEASE])
def test_a_retry_naming_a_reply_at_another_stage_is_refused(stage):
    assert refusal_of_retried(the_call_and_reply(stage=stage), retried()) is not None


def test_a_retry_naming_a_reply_in_another_round_is_refused():
    assert refusal_of_retried(the_call_and_reply(round=1), retried(round=2)) is not None


def test_a_retry_naming_what_nothing_kept_holds_is_refused():
    assert refusal_of_retried(the_call_and_reply(), retried(call_name="another")) is not None


def test_a_retry_naming_only_a_call_is_refused():
    call, _ = the_call_and_reply()
    assert refusal_of_retried((call,), retried()) is not None


def test_a_retry_of_another_works_reply_is_refused():
    kept = tuple(replace(entry, work="work-2") for entry in the_call_and_reply())
    assert refusal_of_retried(kept, retried()) is not None


def draft_tried(number=3, round=1):
    return DraftTried(
        work=WORK,
        stage=Stage.PROPOSE,
        round=round,
        by=MODEL,
        at=NOON,
        number=number,
        cost=1,
        reason=None,
    )


def retried_at_propose(name="3"):
    return Retried(work=WORK, stage=Stage.PROPOSE, round=1, by=WARDEN, at=NOON, call_name=name)


def test_a_retry_at_propose_names_a_kept_try_of_the_draft_there_alone():
    assert refusal_of_retried((draft_tried(),), retried_at_propose()) is None
    for kept in (
        (),
        (draft_tried(number=2),),
        (draft_tried(round=2),),
        the_call_and_reply(stage=Stage.PROPOSE, name="3"),
    ):
        assert refusal_of_retried(kept, retried_at_propose()) == NAMES_NOTHING_TO_RETRY


def stop(name="", round=1):
    number = 1 if name == "" else int(name)
    return Stopped(
        work=WORK,
        stage=Stage.WATCH_AND_REPORT,
        round=round,
        by=INSTANCE,
        at=NOON,
        reason="a stop",
        number=number,
    )


def retried_at_watch_and_report(name="", round=1):
    return Retried(
        work=WORK, stage=Stage.WATCH_AND_REPORT, round=round, by=WARDEN, at=NOON, call_name=name
    )


@pytest.mark.parametrize("name", ["", "2"])
def test_a_retry_at_watch_and_report_naming_a_kept_stop_is_taken(name):
    """D-153: the record takes it, whether or not the work ended; the act and `Place` judge that."""
    assert refusal_of_retried((stop(name),), retried_at_watch_and_report(name)) is None


ELSEWHERE = {
    "nothing": lambda: (),
    "another number": lambda: (stop(""),),
    "another round": lambda: (stop("2", round=2),),
    "a reply of its name": lambda: the_call_and_reply(stage=Stage.WATCH_AND_REPORT, name="2"),
}


@pytest.mark.parametrize("kept", ELSEWHERE.values(), ids=ELSEWHERE.keys())
def test_a_retry_at_watch_and_report_naming_no_kept_stop_there_is_refused(kept):
    refusal = refusal_of_retried(kept(), retried_at_watch_and_report("2"))
    assert refusal == NAMES_NOTHING_TO_RETRY


def test_a_stop_at_release_doesnt_take_a_retry_there():
    at_release = replace(stop(), stage=Stage.RELEASE)
    assert refusal_of_retried((at_release,), retried(call_name="merge")) is not None


@pytest.mark.parametrize("name", ["the health read", "the health read, try 2", "a read"])
def test_a_retry_at_watch_and_report_naming_a_kept_reply_there_is_taken(name):
    """D-157 A: the record takes it; the Warden's act takes it only for a failed health read."""
    kept = the_call_and_reply(stage=Stage.WATCH_AND_REPORT, name=name)
    assert refusal_of_retried(kept, retried_at_watch_and_report(name)) is None


def test_a_retry_at_watch_and_report_naming_a_reply_in_another_round_is_refused():
    kept = the_call_and_reply(stage=Stage.WATCH_AND_REPORT, round=1, name="a read")
    refusal = refusal_of_retried(kept, retried_at_watch_and_report("a read", round=2))
    assert refusal == NAMES_NOTHING_TO_RETRY


@pytest.mark.parametrize(
    ("stage", "name", "names_a_stop"),
    [
        (Stage.WATCH_AND_REPORT, "", True),
        (Stage.WATCH_AND_REPORT, "2", True),
        (Stage.WATCH_AND_REPORT, "the health read", False),
        (Stage.RELEASE, "", False),
        (Stage.RELEASE, "2", False),
    ],
)
def test_which_names_name_a_stop_is_unchanged_by_replies_at_watch_and_report(
    stage, name, names_a_stop
):
    assert names_a_stop_at(stage, name) is names_a_stop
