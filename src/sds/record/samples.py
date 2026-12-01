"""One entry of each kind, and of each kind of call, that one piece of work could hold."""

from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.entries import (
    Accepted,
    AcceptedByCheck,
    Called,
    Entry,
    Moved,
    Outcome,
    Replied,
    StageLine,
    Stopped,
)
from sds.orchestrator.stages import Stage

INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")
MODULE = Actor(ActorKind.MODULE, "module-1")
MODEL = Actor(ActorKind.MODEL, "model-1")

NOON = datetime(2026, 1, 1, 12, 30, 15, 123456, UTC)
WEST = NOON.astimezone(timezone(timedelta(hours=-5)))
ODD = NOON.astimezone(timezone(timedelta(hours=5, minutes=45, seconds=7)))
# The second of the two times that the clock shows 01:30 on that day.
NAMED = datetime(2026, 11, 1, 1, 30, fold=1, tzinfo=ZoneInfo("America/New_York"))


def every_kind(work: str) -> tuple[Entry, ...]:
    """In the order that the work could add them."""
    return (
        Moved(work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON),
        _line(work, Stage.INTAKE, Outcome.NOTHING_NEEDED),
        StageLine(
            work=work,
            stage=Stage.PROPOSE,
            round=1,
            by=INSTANCE,
            at=WEST,
            outcome=Outcome.DONE,
            line='done: "é", \U0001f600, \\, and a second\nline',
            names=("app", "database"),
            facts=(("version", "1.0"), ("empty", "")),
        ),
        *_calls(work),
        _line(work, Stage.VERIFY, Outcome.FAILED),
        Accepted(work=work, stage=Stage.RELEASE, round=2, by=CLIENT, at=NAMED),
        AcceptedByCheck(work=work, stage=Stage.RELEASE, round=2, by=INSTANCE, at=NAMED),
        Stopped(work=work, stage=Stage.MAKE, round=3, by=INSTANCE, at=ODD, reason="the budget"),
    )


def _line(work: str, stage: Stage, outcome: Outcome) -> StageLine:
    return StageLine(
        work=work, stage=stage, round=1, by=INSTANCE, at=NOON, outcome=outcome, line=outcome.value
    )


def _calls(work: str) -> tuple[Entry, ...]:
    ask = PersonCall(name="ask", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)
    asked = called(work, ask)
    said = replied(work, ask.name, Reply(CLIENT, "yes"))
    write = ModelCall(name="write", ask="?", passes=(said.key,))
    build = ModuleCall(
        name="build",
        ask="?",
        module="module-1",
        may_act_on=("app", "database"),
        may_delete=("database",),
    )
    made = Reply(MODULE, "", acted_on=("app", "database"), deleted=("database",), cost=0)
    by_hand = ModuleCall(name="by hand", ask="?", passes=(said.key,), module="module-2")
    return (
        asked,
        said,
        called(work, write),
        # A model's words are kept as they are, whatever text they hold.
        replied(work, write.name, Reply(MODEL, "words \x00 \ud800 {}", cost=2**70)),
        called(work, build),
        replied(work, build.name, made),
        called(work, by_hand, "module-2"),
        replied(work, by_hand.name, Reply(WARDEN, "by hand"), "module-2"),
    )


def called(
    work: str, call: PersonCall | ModelCall | ModuleCall, stands_in_for: str | None = None
) -> Called:
    return Called(
        work=work,
        stage=Stage.MAKE,
        round=1,
        by=INSTANCE,
        at=NOON,
        call=call,
        stands_in_for=stands_in_for,
    )


def replied(work: str, call_name: str, reply: Reply, stood_in_for: str | None = None) -> Replied:
    return Replied(
        work=work,
        stage=Stage.MAKE,
        round=1,
        by=reply.by,
        at=NOON,
        call_name=call_name,
        reply=reply,
        stood_in_for=stood_in_for,
    )
