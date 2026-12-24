from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from sds.intake.change_requests import ChangeRequests
from sds.members_and_directives.footprint import MakePart, ReadsMakeParts
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import Asked, Reply
from sds.orchestrator.conveyor import Orchestrator, StepKind
from sds.orchestrator.entries import (
    Accepted,
    Cancelled,
    Happened,
    Moved,
    Outcome,
    Replied,
    Requested,
    Retried,
    SecretToRotate,
    StageLine,
    Stuck,
    is_repeat,
)
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stage_contract import Returned, StageContract
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Station, Stations
from sds.orchestrator.stop import Switch
from sds.orchestrator.work_name import work_name_in
from sds.propose.draft_tries import MOST_TRIES
from sds.record.cancelled_check import refusal_of_cancelled
from sds.record.errors import (
    RefusedCancelledError,
    RefusedReplyError,
    RefusedRetriedError,
    RefusedStuckError,
)
from sds.record.reply_check import refusal_of
from sds.record.retried_check import refusal_of_retried
from sds.record.rows import check_kind
from sds.record.secret_screen import screen
from sds.record.stuck_check import refusal_of_stuck
from sds.record.work_list import read_each
from sds.record.work_pages import WORKS_ON_A_PAGE, NamesOnAPage
from sds.watch_and_report.stage import WatchAndReportStage

START = datetime(2026, 1, 1, tzinfo=UTC)
# Work someone asked for, that the client approved, unless a test says otherwise. Each default is
# said only with an outcome that ends the stage well and that its fact allows.
DEFAULT_FACTS = {
    DOOR.stage: (DOOR, DOOR.said(Door.SOMEONE_ASKED)),
    APPROVED_BY.stage: (APPROVED_BY, APPROVED_BY.said(Approval.THE_CLIENT)),
}
GOING_ON = {StepKind.MOVED, StepKind.RAN, StepKind.REPLIED}


class InMemoryRecord:
    """Meets the record's contract in memory, refusing what `PostgresRecord` refuses.

    The broken records in `tests/record/test_conformance.py` each change one part of it.
    """

    def __init__(self):
        self.kept = []

    def entries(self, work):
        return tuple(entry for entry in self.kept if entry.work == work)

    def works(self):
        """Every work it holds, as `PostgresWorkList` lists them."""
        return tuple(dict.fromkeys(entry.work for entry in self.kept))

    def gists(self, gist, named=None):
        return read_each(self, gist, named)

    def page(self, number, people, arrived_before=None):
        """A page of its works, as `PostgresWorkPages` gives one, with every work as one that may
        wait, for the reader to judge."""
        added = {}
        for entry in self.kept:
            added.setdefault(entry.work, entry.at)
        names = sorted(added, key=lambda work: (-added[work].timestamp(), work))
        before = (number - 1) * WORKS_ON_A_PAGE
        return NamesOnAPage(
            names=tuple(names[before : before + WORKS_ON_A_PAGE]),
            may_wait=tuple(names),
            works=len(names),
        )

    def opening(self, work):
        """The entry that says whose the work is, as `PostgresWorkList` gives it."""
        kinds = (Requested, Happened, SecretToRotate)
        found = [each for each in self.kept if each.work == work and isinstance(each, kinds)]
        return found[0] if len(found) == 1 else None

    def add(self, entry):
        self.check_kind(entry)
        self.screen(entry)
        if self.is_repeat(entry):
            return
        if isinstance(entry, Replied):
            self.check_reply(entry)
        if isinstance(entry, Stuck):
            self.check_stuck(entry)
        if isinstance(entry, Retried):
            self.check_retried(entry)
        if isinstance(entry, Cancelled):
            self.check_cancelled(entry)
        self.keep(entry)

    def check_kind(self, entry):
        check_kind(entry)

    def screen(self, entry):
        screen(entry)

    def is_repeat(self, entry):
        return is_repeat(self.kept, entry)

    def check_reply(self, entry):
        refusal = refusal_of(self.entries(entry.work), entry)
        if refusal is not None:
            raise RefusedReplyError(refusal)

    def check_stuck(self, entry):
        refusal = refusal_of_stuck(self.entries(entry.work), entry)
        if refusal is not None:
            raise RefusedStuckError(refusal)

    def check_retried(self, entry):
        refusal = refusal_of_retried(self.entries(entry.work), entry)
        if refusal is not None:
            raise RefusedRetriedError(refusal)

    def check_cancelled(self, entry):
        refusal = refusal_of_cancelled(self.entries(entry.work), entry)
        if refusal is not None:
            raise RefusedCancelledError(refusal)

    def keep(self, entry):
        self.kept.append(entry)


class ScriptedStage:
    """Gives back what `script` says, or done.

    Intake and Decide with no facts say the default facts, until `default_facts` is False.
    """

    def __init__(self, stage):
        self.stage = stage
        self.given = []
        self.script = lambda given: Returned(Outcome.DONE, f"{stage.value} was done")
        self.default_facts = True

    def run(self, given):
        self.given.append(given)
        returned = self.script(given)
        if type(returned) is not Returned or not self.default_facts:
            return returned
        if self.stage not in DEFAULT_FACTS or returned.facts:
            return returned
        fact, said = DEFAULT_FACTS[self.stage]
        if returned.outcome in fact.only_when - {Outcome.FAILED}:
            return replace(returned, facts=(said,))
        return returned

    def always(self, outcome):
        self.script = lambda given: Returned(outcome, f"{self.stage.value}: {outcome.value}")

    def calls_then_done(self, call):
        """Calls once in each round, and is done when there's a reply."""

        def script(given):
            if any(entry.key.name == call.name for entry in given.replies()):
                return Returned(Outcome.DONE, "done after the call")
            return Returned(Outcome.CALL, "a station is called", call=call)

        self.script = script


class ScriptedStation:
    def __init__(self, by):
        self.placed = []
        self.by = by
        self.script: Callable[[Asked], Reply | None] = lambda placed: Reply(
            by=self.by, data="a reply"
        )

    def call(self, placed):
        self.placed.append(placed)
        return self.script(placed)


class MakeParts:
    """A footprint reader that gives each member asked about a Make part, for flows whose work
    names its member and passes Make. `tests/orchestrator/make_part/` joins its own."""

    def make_part(self, member):
        asked = Member(member.name, Client(member.client, "made-up identification"))
        return asked, MakePart(asked, "member-repository")


class ScriptedStop:
    def __init__(self):
        self.asked = []
        self.script: Callable[[Stage], Switch] = lambda stage: Switch.CLEAR

    def ask(self, stage):
        self.asked.append(stage)
        return self.script(stage)


class Flow:
    """One orchestrator with a piece of work, and everything around it scripted.

    Its work is mostly asked for, so change requests are taken, as once a release of SDS lifts the
    refusal, unless a test says otherwise."""

    work = "work-1"
    start = START
    client = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
    warden = Actor(ActorKind.WARDEN, "the Warden")
    instance = Actor(ActorKind.INSTANCE, "instance-1")
    model_actor = Actor(ActorKind.MODEL, "model-1")
    module_actor = Actor(ActorKind.MODULE, "module-1")

    def __init__(self):
        self.record = InMemoryRecord()
        self.stages = {stage: ScriptedStage(stage) for stage in Stage}
        self.watch_and_report: WatchAndReportStage | None = None
        self.joined: dict[Stage, StageContract] = {}
        self.stop = ScriptedStop()
        self.person = ScriptedStation(self.client)
        self.model = ScriptedStation(self.model_actor)
        self.module = ScriptedStation(self.module_actor)
        self.modules: dict[str, Station] = {"module-1": self.module}
        self.budget = Budget(attempts=3, cost=100)
        self.limits = TimeLimits({stage: timedelta(hours=1) for stage in Stage})
        self.size_limit = 3
        self.draft_tries = MOST_TRIES
        self.wait = 0
        self.decide_reminder_after = None
        self.now = START
        self.change_requests = ChangeRequests.TAKEN
        self.make_parts: ReadsMakeParts | None = MakeParts()

    @property
    def orchestrator(self):
        joined = {}
        if self.watch_and_report is not None:
            joined[Stage.WATCH_AND_REPORT] = self.watch_and_report
        return Orchestrator(
            instance=self.instance,
            record=self.record,
            stages={**self.stages, **self.joined, **joined},
            stations=Stations(person=self.person, model=self.model, modules=self.modules),
            stop=self.stop,
            budget=self.budget,
            limits=self.limits,
            size_limit=self.size_limit,
            wait=self.wait,
            make_parts=self.make_parts,
            works=self.record,
            decide_reminder_after=self.decide_reminder_after,
            change_requests=self.change_requests,
        )

    def step(self):
        return self.orchestrator.step(self.work, self.now)

    def work_name(self):
        """The work as SDS names it outside the record, from its first entry in the record."""
        return work_name_in(self.work, self.record.entries(self.work))

    def join_watch_and_report(self):
        """Join Watch and report's own stage in place of the scripted one, so the line an ending
        gets at Watch and report is the stage's own."""
        self.watch_and_report = WatchAndReportStage()

    def run(self):
        for _ in range(200):
            step = self.step()
            if step.kind not in GOING_ON:
                return step
        raise AssertionError("the work never stopped moving")

    def run_to(self, stage):
        """Step until the work is at the stage, and the stage hasn't run."""
        for _ in range(200):
            if self.visits() and self.visits()[-1][0] is stage:
                return
            step = self.step()
            if step.kind is StepKind.WAITING:
                self.accept()
        raise AssertionError(f"the work never reached {stage}")

    def run_accepted(self):
        """Run to the end, with the client accepting whatever waits for acceptance."""
        step = self.run()
        while step.kind is StepKind.WAITING:
            self.accept()
            step = self.run()
        return step

    def accept(self, round=None, by=None):
        self.record.add(
            Accepted(
                work=self.work,
                stage=Stage.RELEASE,
                round=round or self.visits()[-1][1],
                by=by or self.client,
                at=self.now,
            )
        )

    def of(self, kind):
        return [entry for entry in self.record.kept if type(entry) is kind]

    def visits(self):
        return [(entry.stage, entry.round) for entry in self.of(Moved)]

    def lines(self):
        return [(entry.stage, entry.round, entry.outcome) for entry in self.of(StageLine)]


@pytest.fixture
def flow():
    return Flow()
