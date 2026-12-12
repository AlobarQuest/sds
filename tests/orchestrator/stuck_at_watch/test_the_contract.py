"""The contract for Watch and report giving work out as stuck (D-158): under the same checks as
Release, it names a reply to one of its own calls in this round and adds nothing else."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import (
    STUCK_ON_A_STOPS_NAME,
    STUCK_ON_NO_REPLY,
    STUCK_WITH_MORE,
    Given,
    Hold,
    Returned,
    contract_problems,
)
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import START

WORK = "work-1"
REVERT = "revert"
MODULE = Actor(ActorKind.MODULE, "module-1")
WATCH = Stage.WATCH_AND_REPORT


def replied(stage=WATCH, round=2, call_name=REVERT):
    place = {"work": WORK, "stage": stage, "round": round, "at": START}
    return Replied(**place, by=MODULE, call_name=call_name, reply=Reply(MODULE, "words"))


def given(*entries, stage=WATCH):
    return Given(WORK, stage, 2, entries)


def stuck(stuck_on=REVERT, **more):
    return Returned(Outcome.STUCK, "the work is stuck", stuck_on=stuck_on, **more)


def test_stuck_naming_this_rounds_reply_to_its_call_has_no_problems():
    assert contract_problems(given(replied()), stuck()) == ()


@pytest.mark.parametrize(
    "entries",
    [
        (),
        (replied(call_name="another"),),
        (replied(round=1),),
        (replied(stage=Stage.RELEASE),),
    ],
    ids=["no reply", "another call's", "another round's", "Release's"],
)
def test_stuck_names_a_reply_to_its_own_call_in_this_round(entries):
    assert contract_problems(given(*entries), stuck()) == (STUCK_ON_NO_REPLY,)


@pytest.mark.parametrize(
    "more",
    [
        {"call": ModuleCall(name="another", ask="asks", module="module-1")},
        {"names": ("member-1",)},
        {"facts": (("door", "someone asked"),)},
        {"held": Hold(read=REVERT, commit="7" * 40)},
    ],
    ids=["a call", "names", "facts", "a hold"],
)
def test_stuck_adds_nothing_else(more):
    assert contract_problems(given(replied()), stuck(**more)) == (STUCK_WITH_MORE,)


def test_stuck_on_a_call_with_a_stops_name_is_refused_since_its_entry_would_be():
    entries = given(replied(call_name="2"))
    assert contract_problems(entries, stuck("2")) == (STUCK_ON_A_STOPS_NAME,)


def test_at_release_a_call_with_a_number_for_its_name_may_be_stuck_on():
    entries = given(replied(stage=Stage.RELEASE, call_name="2"), stage=Stage.RELEASE)
    assert contract_problems(entries, stuck("2")) == ()
