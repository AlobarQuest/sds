"""Move one piece of work along, one act at a time.

A step reads the record, asks the Warden's stop, and does at most one act: a move, one run of a
stage, or one call to a station. Running a step again is safe at every point.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import Asked, Call, ModelCall, reply_problem
from sds.orchestrator.entries import (
    AcceptedByCheck,
    Called,
    Entry,
    Moved,
    Outcome,
    Replied,
    StageLine,
    Stopped,
    check_time,
)
from sds.orchestrator.limits import PastLimit, TimeLimits
from sds.orchestrator.next_move import Finish, MoveTo, Stop, UnstatedCaseError, Wait, next_move
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.record import Record
from sds.orchestrator.stage_contract import (
    Returned,
    StageContract,
    contract_problems,
    given_to_a_stage,
)
from sds.orchestrator.stages import FIRST, Stage
from sds.orchestrator.stations import Stations
from sds.orchestrator.stop import Switch, WardensStop, read_stop


class StepKind(Enum):
    MOVED = "the work moved"
    RAN = "the stage ran"
    REPLIED = "a station replied"
    WAITING = "the work waits"
    HELD = "the Warden's stop holds the work"
    REFUSED = "what happens next is refused"
    STOPPED = "the work is stopped"
    FINISHED = "the work is finished"


@dataclass(frozen=True)
class Step:
    kind: StepKind
    reason: str = ""

    @property
    def alert(self) -> bool:
        return self.kind in (StepKind.REFUSED, StepKind.STOPPED)


class StageRaisedError(Exception):
    """A stage raised in place of giving back an outcome. The message names the stage."""


class StationRaisedError(Exception):
    """A station raised in place of replying. The message names the stage and the call."""


@dataclass(frozen=True, kw_only=True)
class Orchestrator:
    instance: Actor
    record: Record
    stages: Mapping[Stage, StageContract]
    stations: Stations
    stop: WardensStop
    budget: Budget
    limits: TimeLimits

    def __post_init__(self) -> None:
        if type(self.instance) is not Actor or self.instance.kind is not ActorKind.INSTANCE:
            raise ValueError("the orchestrator acts as an instance")
        if self.stop is None:
            raise ValueError("the orchestrator needs the Warden's stop")
        if not isinstance(self.budget, Budget):
            raise ValueError("the orchestrator needs a budget")
        if not isinstance(self.limits, TimeLimits):
            raise ValueError("the orchestrator needs its limits")
        for name, stage in self.stages.items():
            if stage.stage is not name:
                raise ValueError(f"the stage joined as {name.value} says it's another")

    def past_limit(self, work: str, now: datetime) -> PastLimit | None:
        """Whether the work has been where it is for too long."""
        place = where_it_stands(work, self.record.entries(work))
        if place is None:
            raise ValueError(f"{work} hasn't entered the flow")
        return self.limits.past(place, now)

    def step(self, work: str, now: datetime) -> Step:
        check_time(now)
        entries = self.record.entries(work)
        place = where_it_stands(work, entries)
        if place is not None and place.stopped is not None:
            return Step(StepKind.STOPPED, place.stopped.reason)
        if place is not None and place.finished:
            return Step(StepKind.FINISHED)
        stop = read_stop(self.stop, FIRST if place is None else place.stage)
        if stop.switch is not Switch.CLEAR:
            return Step(StepKind.HELD, stop.reason)
        if place is None:
            return self._move(work, FIRST, 1, now)
        if place.line is not None:
            return self._go_on(place, place.line, now)
        if place.unanswered is not None:
            return self._ask(place, place.unanswered, entries, now)
        return self._run(place, entries, now)

    def _move(self, work: str, stage: Stage, round: int, now: datetime) -> Step:
        self.record.add(Moved(work=work, stage=stage, round=round, by=self.instance, at=now))
        return Step(StepKind.MOVED)

    def _go_on(self, place: Place, line: StageLine, now: datetime) -> Step:
        try:
            then = next_move(place, line.outcome, self.budget)
        except UnstatedCaseError as case:
            return Step(StepKind.REFUSED, f"the model doesn't say what follows: {case}")
        if isinstance(then, Finish):
            return Step(StepKind.FINISHED)
        if isinstance(then, Wait):
            return Step(StepKind.WAITING, then.reason)
        self._account_for(then, place, now)
        if isinstance(then, Stop):
            return self._stop(place, then.reason, now)
        if then.accepted_by_check:
            self.record.add(
                AcceptedByCheck(
                    work=place.work, stage=then.stage, round=then.round, by=self.instance, at=now
                )
            )
        return self._move(place.work, then.stage, then.round, now)

    def _account_for(self, then: MoveTo | Stop, place: Place, now: datetime) -> None:
        why = f"nothing was needed, because {place.stage.value} failed"
        for stage in then.accounts_for:
            self._add_line(place, stage, Returned(Outcome.NOTHING_NEEDED, why), now)

    def _add_line(self, place: Place, stage: Stage, returned: Returned, now: datetime) -> None:
        self.record.add(
            StageLine(
                work=place.work,
                stage=stage,
                round=place.round,
                by=self.instance,
                at=now,
                outcome=returned.outcome,
                line=returned.line,
                names=returned.names,
                facts=returned.facts,
            )
        )

    def _stop(self, place: Place, reason: str, now: datetime) -> Step:
        self.record.add(
            Stopped(
                work=place.work,
                stage=place.stage,
                round=place.round,
                by=self.instance,
                at=now,
                reason=reason,
            )
        )
        return Step(StepKind.STOPPED, reason)

    def _run(self, place: Place, entries: Sequence[Entry], now: datetime) -> Step:
        overspent = self.budget.is_overspent(place)
        if overspent is not None:
            return self._stop(place, overspent, now)
        stage = self.stages.get(place.stage)
        if stage is None:
            return Step(StepKind.REFUSED, f"{place.stage.value} isn't joined")
        given = given_to_a_stage(place, entries)
        try:
            returned = stage.run(given)
        except Exception as error:
            raise StageRaisedError(f"{place.work}: {place.stage.value} raised") from error
        problems = contract_problems(given, returned)
        if problems:
            return Step(StepKind.REFUSED, f"{place.stage.value}: {'; '.join(problems)}")
        if returned.call is not None:
            return self._place_call(place, returned.call, now)
        self._add_line(place, place.stage, returned, now)
        return Step(StepKind.RAN)

    def _place_call(self, place: Place, call: Call, now: datetime) -> Step:
        """Put the call in the record. The next step asks the station."""
        if place.stage is Stage.MAKE and isinstance(call, ModelCall):
            refused = self.budget.refuses_a_model_call(place)
            if refused is not None:
                return self._stop(place, refused, now)
        self.record.add(
            Called(
                work=place.work,
                stage=place.stage,
                round=place.round,
                by=self.instance,
                at=now,
                call=call,
                stands_in_for=self.stations.stands_in_for(call),
            )
        )
        return Step(StepKind.RAN)

    def _ask(self, place: Place, called: Called, entries: Sequence[Entry], now: datetime) -> Step:
        call = called.call
        station = self.stations.taking(call, called.stands_in_for)
        if station is None:
            return Step(StepKind.REFUSED, f"no station takes {call.name} at {place.stage.value}")
        asked = self._what_is_asked(place, called, entries)
        try:
            reply = station.call(asked)
        except Exception as error:
            raise StationRaisedError(
                f"{place.work}: the station called {call.name} at {place.stage.value} raised"
            ) from error
        if reply is None:
            return Step(StepKind.WAITING, f"{call.name} has no reply yet")
        problem = reply_problem(asked, reply)
        if problem is not None:
            return self._stop(place, f"the reply to {call.name} is refused: {problem}", now)
        self.record.add(
            Replied(
                work=place.work,
                stage=place.stage,
                round=place.round,
                by=reply.by,
                at=now,
                call_name=call.name,
                reply=reply,
                stood_in_for=called.stands_in_for,
            )
        )
        return Step(StepKind.REPLIED)

    def _what_is_asked(self, place: Place, called: Called, entries: Sequence[Entry]) -> Asked:
        call = called.call
        said = {entry.key: entry.reply.data for entry in entries if isinstance(entry, Replied)}
        has_budget = place.stage is Stage.MAKE and isinstance(call, ModelCall)
        return Asked(
            work=place.work,
            stage=place.stage,
            round=place.round,
            call=call,
            passed=tuple(said[key] for key in call.passes),
            cost_limit=self.budget.cost - place.cost if has_budget else None,
            stands_in_for=called.stands_in_for,
        )
