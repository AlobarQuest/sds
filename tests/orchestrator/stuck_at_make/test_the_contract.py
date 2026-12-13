"""The contract for Make giving work out as stuck (D-165): under the same checks as Release and
Watch and report, it names a reply to one of its own calls in this round and adds nothing else.
Intake, Propose, Decide, and Verify never give work out as stuck."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import (
    NOT_A_STUCK_STAGE,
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
INSTALL = "install"
MODULE = Actor(ActorKind.MODULE, "module-1")


def replied(stage=Stage.MAKE, round=2, call_name=INSTALL):
    place = {"work": WORK, "stage": stage, "round": round, "at": START}
    return Replied(**place, by=MODULE, call_name=call_name, reply=Reply(MODULE, "words"))


def given(*entries, stage=Stage.MAKE):
    return Given(WORK, stage, 2, entries)


def stuck(stuck_on=INSTALL, **more):
    return Returned(Outcome.STUCK, "the work is stuck", stuck_on=stuck_on, **more)


def test_stuck_from_make_naming_this_rounds_reply_has_no_problems():
    assert contract_problems(given(replied()), stuck()) == ()


@pytest.mark.parametrize(
    "entries",
    [(), (replied(call_name="another"),), (replied(round=1),), (replied(stage=Stage.RELEASE),)],
    ids=["no reply", "another call's", "another round's", "Release's"],
)
def test_stuck_from_make_names_a_reply_to_its_own_call_in_this_round(entries):
    assert contract_problems(given(*entries), stuck()) == (STUCK_ON_NO_REPLY,)


@pytest.mark.parametrize(
    "more",
    [
        {"call": ModuleCall(name="again", ask="install again", module="module-1")},
        {"names": ("app",)},
        {"facts": (("why", "a fact"),)},
        {"held": Hold(read="read", commit=None)},
    ],
    ids=["a call", "names", "facts", "a hold"],
)
def test_stuck_from_make_adds_nothing_else(more):
    assert contract_problems(given(replied()), stuck(**more)) == (STUCK_WITH_MORE,)


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE, Stage.VERIFY])
def test_stuck_from_a_stage_before_make_or_from_verify_fails(stage):
    problems = contract_problems(given(replied(stage=stage), stage=stage), stuck())
    assert problems == (NOT_A_STUCK_STAGE,)


def test_the_refusal_names_the_stages_that_give_work_out_as_stuck():
    assert NOT_A_STUCK_STAGE == "only Make, Release, and Watch and report give work out as stuck"
