"""The contract for a stage that gives work out as stuck: only Make (D-165), Release (D-127), and
Watch and report (D-158), naming a reply to one of its own calls in this round, and with nothing else to add."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import (
    NOT_A_STUCK_STAGE,
    STUCK_ON_NO_REPLY,
    STUCK_ON_NOT_STUCK,
    STUCK_WITH_MORE,
    Given,
    Returned,
    contract_problems,
)
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import START

WORK = "work-1"
MERGE = "merge"
MODULE = Actor(ActorKind.MODULE, "module-1")
STUCK_STAGES = [Stage.MAKE, Stage.RELEASE, Stage.WATCH_AND_REPORT]


def replied(stage=Stage.RELEASE, round=1, call_name=MERGE):
    place = {"work": WORK, "stage": stage, "round": round, "at": START}
    return Replied(**place, by=MODULE, call_name=call_name, reply=Reply(MODULE, "words"))


def given(stage=Stage.RELEASE, round=1, entries=None):
    held = (replied(stage),) if entries is None else entries
    return Given(WORK, stage, round, held)


def stuck(stuck_on=MERGE, line="the work is stuck", **more):
    return Returned(Outcome.STUCK, line, stuck_on=stuck_on, **more)


@pytest.mark.parametrize("stage", STUCK_STAGES)
def test_stuck_naming_this_rounds_reply_has_no_problems(stage):
    assert contract_problems(given(stage), stuck()) == ()


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage not in STUCK_STAGES])
def test_only_make_release_and_watch_and_report_give_work_out_as_stuck(stage):
    assert NOT_A_STUCK_STAGE in contract_problems(given(stage), stuck())


@pytest.mark.parametrize("stuck_on", [None, "", "  ", 3])
def test_stuck_names_the_reply_it_is_stuck_on(stuck_on):
    assert contract_problems(given(), stuck(stuck_on)) == (STUCK_ON_NO_REPLY,)


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED, Outcome.FAILED])
def test_a_reply_named_as_stuck_on_comes_only_with_stuck(outcome):
    returned = Returned(outcome, "a line", stuck_on=MERGE)
    assert contract_problems(given(), returned) == (STUCK_ON_NOT_STUCK,)


def test_a_call_with_a_reply_named_as_stuck_on_is_refused():
    call = ModuleCall(name="another", ask="asks", module="module-1")
    returned = Returned(Outcome.CALL, "a line", call=call, stuck_on=MERGE)
    assert STUCK_ON_NOT_STUCK in contract_problems(given(), returned)


@pytest.mark.parametrize(
    "more",
    [
        {"call": ModuleCall(name="another", ask="asks", module="module-1")},
        {"names": ("member-1",)},
        {"facts": (("door", "someone asked"),)},
    ],
    ids=["a call", "names", "facts"],
)
def test_stuck_adds_no_call_names_or_facts(more):
    assert contract_problems(given(), stuck(**more)) == (STUCK_WITH_MORE,)


@pytest.mark.parametrize(
    "entries",
    [
        (),
        (replied(call_name="another"),),
        (replied(round=1),),
        (replied(stage=Stage.VERIFY, round=2),),
    ],
    ids=["no reply", "another call's", "another round's", "another stage's"],
)
def test_stuck_names_a_reply_to_this_stages_call_in_this_round(entries):
    assert contract_problems(given(round=2, entries=entries), stuck()) == (STUCK_ON_NO_REPLY,)


def test_stuck_still_needs_a_line():
    problems = contract_problems(given(), stuck(line=" "))
    assert problems == ("it gave back no line for the record",)
