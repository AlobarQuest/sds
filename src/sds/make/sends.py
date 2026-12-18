"""The record of one model call's sends at Make (rules 28 and 37).

Before each send the model loop adds a `ModelSendStarted`, with the most the send may cost, and once
the send answers a `ModelSent` with the same number and what it cost, which settles it. A send is
numbered after every send of the call already in the record, over every run of the call, so no two
share a number. What the call's sends count is the budget's count (`place.sends_cost`): a send
started and never settled counts the most it was allowed.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Protocol

from sds.orchestrator.actors import Actor
from sds.orchestrator.calls import Asked
from sds.orchestrator.entries import Entry, ModelSendStarted, ModelSent
from sds.orchestrator.place import sends_cost
from sds.orchestrator.stages import Stage


class KeepsSends(Protocol):
    """The part of the record the loop uses: the work's entries, for the sends already there, and
    the one path that adds an entry, for a send."""

    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


class Sends:
    """One model call's sends, as `asking` names the call, kept by `actor`."""

    def __init__(
        self, record: KeepsSends, asking: Asked, actor: Actor, clock: Callable[[], datetime]
    ) -> None:
        self._record = record
        self._asking = asking
        self._actor = actor
        self._clock = clock

    def _ours(self) -> list[ModelSendStarted | ModelSent]:
        key = (self._asking.round, self._asking.call.name)
        return [
            entry
            for entry in self._record.entries(self._asking.work)
            if isinstance(entry, ModelSendStarted | ModelSent)
            and (entry.round, entry.call_name) == key
        ]

    def any_settled(self) -> bool:
        """Whether a send of the call answered and was settled, in any run of it."""
        return any(type(entry) is ModelSent for entry in self._ours())

    def counted(self) -> int:
        """What the call's sends in the record count."""
        asking = self._asking
        return sends_cost(self._record.entries(asking.work))[(asking.round, asking.call.name)]

    def started(self, most_cost: int) -> int:
        """Add the start of the next send, which may cost `most_cost`, and give back its number."""
        asking = self._asking
        number = max((entry.number for entry in self._ours()), default=0) + 1
        self._record.add(
            ModelSendStarted(
                work=asking.work,
                stage=Stage.MAKE,
                round=asking.round,
                by=self._actor,
                at=self._clock(),
                call_name=asking.call.name,
                number=number,
                most_cost=most_cost,
            )
        )
        return number

    def settled(self, number: int, cost: int) -> None:
        asking = self._asking
        self._record.add(
            ModelSent(
                work=asking.work,
                stage=Stage.MAKE,
                round=asking.round,
                by=self._actor,
                at=self._clock(),
                call_name=asking.call.name,
                number=number,
                cost=cost,
            )
        )
