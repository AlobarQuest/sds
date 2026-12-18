"""What a station is asked, and what it replies.

A stage doesn't call a station. It gives back the call, and the orchestrator places it.
"""

from dataclasses import dataclass
from typing import NamedTuple

from sds.orchestrator.actors import PEOPLE, Actor, ActorKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import WorkName


class EntryKey(NamedTuple):
    """What makes an entry the same entry when a step is repeated."""

    kind: str
    work: str
    stage: Stage
    round: int
    name: str


@dataclass(frozen=True, kw_only=True)
class Call:
    """`name` is one call in a round: the same name again is the same call.

    `passes` are the keys of replies whose data the station is given.
    """

    name: str
    ask: str
    passes: tuple[EntryKey, ...] = ()


@dataclass(frozen=True, kw_only=True)
class PersonCall(Call):
    of: ActorKind


@dataclass(frozen=True, kw_only=True)
class ModelCall(Call):
    pass


@dataclass(frozen=True, kw_only=True)
class ModuleCall(Call):
    module: str
    may_act_on: tuple[str, ...] = ()
    may_delete: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class Asked:
    """Everything a station is told.

    `cost_limit` is the most a model may spend, where a budget applies. `stands_in_for` is the
    module that a person stands in for. `work_name` is the work as SDS names it outside the record
    (`work_name`), which the conveyor gives, for a station that names something from the work.
    """

    work: str
    stage: Stage
    round: int
    call: Call
    passed: tuple[str, ...] = ()
    cost_limit: int | None = None
    stands_in_for: str | None = None
    work_name: WorkName | None = None


@dataclass(frozen=True)
class Reply:
    by: Actor
    data: str = ""
    acted_on: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()
    cost: int = 0


def who_may_reply(asked: Asked) -> frozenset[ActorKind]:
    call = asked.call
    if asked.stands_in_for is not None:
        return PEOPLE
    if isinstance(call, PersonCall):
        return frozenset({call.of})
    if isinstance(call, ModelCall):
        return frozenset({ActorKind.MODEL})
    if isinstance(call, ModuleCall):
        return frozenset({ActorKind.MODULE})
    raise ValueError(f"not a kind of call: {type(call).__name__}")


def reply_problem(asked: Asked, reply: object) -> str | None:
    """What is wrong with a reply, without repeating anything that it says."""
    if type(reply) is not Reply:
        return "it isn't a reply"
    if type(reply.by) is not Actor:
        return "it doesn't name an actor"
    if reply.by.kind not in who_may_reply(asked):
        return f"it's from {reply.by.kind.value}"
    if type(reply.data) is not str:
        return "its data isn't text"
    if not _is_names(reply.acted_on) or not _is_names(reply.deleted):
        return "what it acted on or deleted isn't a list of names"
    if type(reply.cost) is not int or reply.cost < 0:
        return "its cost can't be counted"
    call = asked.call
    may_act_on = call.may_act_on if isinstance(call, ModuleCall) else ()
    may_delete = call.may_delete if isinstance(call, ModuleCall) else ()
    if not set(reply.acted_on) <= set(may_act_on):
        return "it acted on something the call doesn't name"
    if not set(reply.deleted) <= set(may_delete):
        return "it deleted something the call doesn't name"
    return None


def _is_names(value: object) -> bool:
    return type(value) is tuple and all(type(name) is str for name in value)
