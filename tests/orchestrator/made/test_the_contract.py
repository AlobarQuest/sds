"""The contract for a stage that gives back what Make made (D-141, D-165 A): only Make, naming a
module's reply to its own call in this round, with a candidate, in a round with no `Made` yet, and
with nothing else to add."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Entry, Made, Outcome, Replied
from sds.orchestrator.stage_contract import (
    HELD_ON_NOT_HELD,
    MADE_IN_A_MADE_ROUND,
    MADE_NO_CANDIDATE,
    MADE_ON_A_REPLY_NOT_A_MODULES,
    MADE_ON_NO_REPLY,
    MADE_ON_NOT_MADE,
    MADE_WITH_MORE,
    NOT_MAKE,
    Given,
    Hold,
    Making,
    Returned,
    contract_problems,
)
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import START
from tests.orchestrator.made.conftest import CANDIDATE, WRITE, made

WORK = "work-1"
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE = Actor(ActorKind.MODULE, "module-1")


def call_and_reply(
    name=WRITE, stage=Stage.MAKE, round=1, by=MODULE, replied=True
) -> tuple[Entry, ...]:
    place = {"work": WORK, "stage": stage, "round": round, "at": START}
    called = Called(**place, by=INSTANCE, call=ModuleCall(name=name, ask="?", module="module-1"))
    reply = Replied(**place, by=by, call_name=name, reply=Reply(by, "words"))
    return (called, reply) if replied else (called,)


def given(stage=Stage.MAKE, round=1, entries=call_and_reply()):
    return Given(WORK, stage, round, entries)


def test_made_on_a_modules_reply_in_this_round_at_make_has_no_problems():
    assert contract_problems(given(), made()) == ()


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.MAKE])
def test_only_make_gives_back_what_it_made(stage):
    entries = call_and_reply(stage=stage)
    assert contract_problems(given(stage, entries=entries), made()) == (NOT_MAKE,)


@pytest.mark.parametrize(
    "outcome",
    [outcome for outcome in Outcome if outcome is not Outcome.MADE],
)
def test_what_was_made_comes_only_with_made(outcome):
    returned = Returned(outcome, "a line", made=Making(WRITE, CANDIDATE))
    assert contract_problems(given(), returned) == (MADE_ON_NOT_MADE,)


@pytest.mark.parametrize(
    "more",
    [
        {"call": ModuleCall(name="another", ask="asks", module="module-1")},
        {"names": ("member-1",)},
        {"facts": (("door", "someone asked"),)},
        {"stuck_on": WRITE},
        {"held": Hold(WRITE, "7" * 40)},
    ],
    ids=["a call", "names", "facts", "a reply it's stuck on", "a hold"],
)
def test_made_adds_nothing_else(more):
    assert contract_problems(given(), made(**more)) == (MADE_WITH_MORE,)


def test_a_hold_with_made_is_refused_as_made_with_more_and_not_as_a_hold_without_held():
    assert HELD_ON_NOT_HELD not in contract_problems(given(), made(held=Hold(WRITE, "7" * 40)))


@pytest.mark.parametrize(
    "entries",
    [
        (),
        call_and_reply(replied=False),
        call_and_reply(name="another call"),
        call_and_reply(round=2),
        call_and_reply(stage=Stage.DECIDE),
    ],
    ids=["nothing", "the call with no reply", "another call's reply", "another round", "Decide"],
)
def test_made_names_a_reply_to_this_stages_own_call_in_this_round(entries):
    assert contract_problems(given(entries=entries), made()) == (MADE_ON_NO_REPLY,)


@pytest.mark.parametrize("name", [None, "", " ", 7])
def test_made_names_its_reply_by_a_call_name(name):
    assert contract_problems(given(), made(reply=name)) == (MADE_ON_NO_REPLY,)


NOT_A_MODULE = sorted(Replied.by_whom - {ActorKind.MODULE}, key=lambda kind: kind.name)


@pytest.mark.parametrize("kind", NOT_A_MODULE, ids=[kind.name for kind in NOT_A_MODULE])
def test_made_rests_only_on_a_modules_reply(kind):
    entries = call_and_reply(by=Actor(kind, "someone"))
    assert contract_problems(given(entries=entries), made()) == (MADE_ON_A_REPLY_NOT_A_MODULES,)


def test_a_round_that_already_has_what_make_made_is_refused_another():
    kept = Made(work=WORK, stage=Stage.MAKE, round=1, by=MODULE, at=START, candidate=CANDIDATE)
    entries = (*call_and_reply(), kept)
    assert contract_problems(given(entries=entries), made()) == (MADE_IN_A_MADE_ROUND,)


def test_what_an_earlier_round_made_doesnt_refuse_this_rounds():
    kept = Made(work=WORK, stage=Stage.MAKE, round=1, by=MODULE, at=START, candidate=CANDIDATE)
    entries = (kept, *call_and_reply(round=2))
    assert contract_problems(given(round=2, entries=entries), made()) == ()


@pytest.mark.parametrize(
    "candidate",
    [None, "a commit", CANDIDATE.content()],
    ids=["none", "text", "its content"],
)
def test_made_holds_a_candidate(candidate):
    assert contract_problems(given(), made(candidate=candidate)) == (MADE_NO_CANDIDATE,)


def test_made_without_what_it_made_is_refused():
    returned = Returned(Outcome.MADE, "made")
    assert contract_problems(given(), returned) == (MADE_ON_NO_REPLY, MADE_NO_CANDIDATE)


def test_made_still_needs_a_line():
    returned = Returned(Outcome.MADE, " ", made=Making(WRITE, CANDIDATE))
    assert contract_problems(given(), returned) == ("it gave back no line for the record",)
