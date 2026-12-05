"""A stage's tries of one call, built entry by entry: what `this_round.tries` is given.

Each try is a `Called` and, when it has one, its `Replied`, at Verify, in the round named. The work
adds its own door's first entry, which names its member.
"""

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Happened, Replied
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from tests.orchestrator.conftest import START

WORK = "work-1"
NAME = "the made-up read"
STAGE = Stage.VERIFY
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE = Actor(ActorKind.MODULE, "module-1")
PERSON = Actor(ActorKind.WARDEN, "the Warden")

FIRST = Happened(
    work=WORK,
    stage=Stage.INTAKE,
    round=1,
    by=MODULE,
    at=START,
    client="client-1",
    member="member-1",
    fact="made-up fact",
    kind="made-up change",
)


def called(number, round=1, name=NAME, stage=STAGE):
    call = ModuleCall(name=try_name(name, number), ask="the same ask", module="github")
    return Called(work=WORK, stage=stage, round=round, by=INSTANCE, at=START, call=call)


def replied(number, data="a reply", round=1, name=NAME, by=MODULE, stood_in_for=None, stage=STAGE):
    return Replied(
        work=WORK,
        stage=stage,
        round=round,
        by=by,
        at=START,
        call_name=try_name(name, number),
        reply=Reply(by=by, data=data),
        stood_in_for=stood_in_for,
    )


def answered(*numbers, round=1):
    """Each try in `numbers`, called and replied to, in `round`."""
    return tuple(
        entry
        for number in numbers
        for entry in (called(number, round), replied(number, f"try {number}", round))
    )


def given(*entries, round=1):
    return Given(WORK, STAGE, round, (FIRST, *entries))
