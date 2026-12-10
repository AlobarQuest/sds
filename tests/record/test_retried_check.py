"""Whether the record takes the Warden's retry: it names a kept stuck entry, or a kept reply at
Release, at its work, round, and call name (HQ decisions D-127, D-144, and D-145)."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Retried, Stuck
from sds.orchestrator.stages import Stage
from sds.record.retried_check import refusal_of_retried
from sds.record.samples import INSTANCE, MODULE, NOON, WARDEN, called, replied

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
