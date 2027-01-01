"""House rule 4 end to end: the restart lane over a made-up app, and the conveyor with every real
stage, the real health call, and the secret store station with a made-up landlord restart caller.
Nothing here is real, and nothing reaches the network."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from sds.checks.result import Answer
from sds.decide.stage import DecideStage
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_restart import Restart, RestartAnswer, couldnt_restart
from sds.intake.change_requests import CHANGE_REQUESTS
from sds.intake.fact_texts import FACT_TEXTS
from sds.intake.kinds_of_fact import KINDS_OF_FACT
from sds.intake.restart_lane import AppBack, AppDown, OnAgain, RestartLane
from sds.intake.stage import IntakeStage
from sds.members_and_directives.coverage import Known
from sds.members_and_directives.footprint import Deploys
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS, KINDS_OF_CHANGE
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.modules.secret_store.station import SecretStoreStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Happened, Held, Moved, Replied, StageLine, Stuck
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from sds.propose.stage import ProposeStage
from sds.record.member_entries import MemberName
from sds.record.samples import BEFORE
from sds.release.stage import ReleaseStage
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.stage import VerifyStage
from sds.watch_and_report.stage import WatchAndReportStage
from tests.make.stage.conftest import STAGE as MAKE
from tests.orchestrator.conftest import Flow, InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)
CLIENT = Client(name="client-a", identification="a passkey")
MEMBER = Member(name="member-a", client=CLIENT)
NAME = MemberName.of(MEMBER)
APP = "member-a-app"
SECOND = Member(name="member-b", client=CLIENT)
SECONDS_NAME = MemberName.of(SECOND)
SECONDS_APP = "member-b-app"
# A work of the member's that a test stands somewhere by hand.
STANDING = "reported fact: a work of member-a"
HOST = "member-a.example.test"
HEALTH_PATH = "/health"
FAILED = HealthAnswer(Answer.FAILED, reason="the app answered 503, not 200")
COULDNT = HealthAnswer(Answer.COULDNT_CHECK, reason="the app gave no answer")
PASSED = HealthAnswer(Answer.PASSED)


@dataclass
class MadeUpApp:
    """The member's app: down until it's restarted, then up, unless it `stays_down`. Each health
    read is kept; `answers`, when given, are the next reads' answers, in order."""

    up: bool = False
    stays_down: bool = False
    answers: list[HealthAnswer] = field(default_factory=list)
    reads: int = 0

    def read(self, host, path):
        assert (host, path) == (HOST, HEALTH_PATH)
        self.reads += 1
        if self.answers:
            return self.answers.pop(0)
        return PASSED if self.up else FAILED


@dataclass
class MadeUpRestarts:
    """The landlord's restart caller: the app is restarted at most once for each ask id, as the
    landlord's contract says. `refuse` refuses every ask, and `unsure` answers couldn't check that
    many times first."""

    app: MadeUpApp
    refuse: bool = False
    unsure: int = 0
    asked: list[tuple[str, str]] = field(default_factory=list)
    restarted: list[str] = field(default_factory=list)

    def restart(self, resource, ask_id):
        self.asked.append((resource, ask_id))
        if self.refuse:
            return RestartAnswer(Restart.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
        if self.unsure:
            self.unsure -= 1
            return couldnt_restart("the landlord answered 503, which its contract doesn't name")
        if ask_id not in self.restarted:
            self.restarted.append(ask_id)
            self.app.up = not self.app.stays_down
        return RestartAnswer(Restart.STARTED, resource=resource)


class NoLandlord:
    """The landlord caller's other asks, none of which a restart asks."""

    def _never(self, *args, **kwargs):
        raise AssertionError("a restart asked the landlord caller")

    deploy = set_variable = start_launch = run_in_launch = close_network = _never
    remove_launch = github_token = read_out = write_files = place_secret = _never


class HealthStation:
    """The health module's station, reading the made-up app once a call."""

    actor = Actor(ActorKind.MODULE, health.MODULE)

    def __init__(self, app):
        self.app = app

    def call(self, asked):
        host, path = health.asked(asked.call.ask)
        return Reply(by=self.actor, data=health.reply(host, path, self.app.read(host, path)))


class Footprints:
    """Each member's Release part: the made-up app stands behind both members' health address."""

    def release_part(self, member):
        its, app = {NAME: (MEMBER, APP), SECONDS_NAME: (SECOND, SECONDS_APP)}[member]
        return its, Deploys(
            member=its,
            app=app,
            running_commit_host=HOST,
            running_commit_path="/version",
            health_host=HOST,
            health_path=HEALTH_PATH,
        )


class Reads:
    def read(self, client, member):
        return MEMBER, Known(directives=(), house_rule_kinds=HOUSE_RULE_KINDS, turned_off=())


class Clear:
    def __init__(self):
        self.switch = Switch.CLEAR

    def ask(self, stage):
        return self.switch


class RestartFlow(Flow):
    """The conveyor with the real stages, and house rule 4's lane, over one member's made-up app."""

    def __init__(self):
        super().__init__()
        self.change_requests = CHANGE_REQUESTS
        self.record = InMemoryRecord()
        self.member_record = InMemoryMemberRecord()
        self.now = NOW
        self.app = MadeUpApp()
        self.restarts = MadeUpRestarts(self.app)
        self.stop = Clear()
        self.make_parts = None
        self.modules = {
            SECRET_STORE: SecretStoreStation(
                Actor(ActorKind.MODULE, SECRET_STORE),
                NoLandlord(),
                clock=lambda: self.now,
                restarts=self.restarts,
            ),
            health.MODULE: HealthStation(self.app),
        }
        stages = {
            Stage.INTAKE: IntakeStage(),
            Stage.PROPOSE: ProposeStage(),
            Stage.DECIDE: DecideStage(kinds=frozenset(KINDS_OF_CHANGE), reads=Reads()),
            Stage.MAKE: MAKE,
            Stage.VERIFY: VerifyStage(kind_checks=KIND_CHECKS),
            Stage.RELEASE: ReleaseStage(),
            Stage.WATCH_AND_REPORT: WatchAndReportStage(),
        }
        self.joined.update({stage: cast(StageContract, run) for stage, run in stages.items()})
        self.lane = self.a_lane()
        self.downs: list[AppDown] = []
        self.backs: list[AppBack] = []

    def a_lane(self, **changes):
        lane = RestartLane(
            members=lambda: Portfolio(CLIENT, [MEMBER]),
            parts=Footprints(),
            health=self.app.read,
            record=self.member_record,
            works=self.record,
            stop=self.stop,
            off=frozenset(),
            every=timedelta(minutes=5),
            attempts=3,
            window=timedelta(hours=1),
            couldnt_check_after=timedelta(hours=1),
            limits=self.limits,
        )
        return replace(lane, **changes)

    @property
    def orchestrator(self):
        return replace(
            super().orchestrator,
            members=self.member_record,
            facts=KINDS_OF_FACT,
            texts=FACT_TEXTS,
            release_parts=Footprints(),
            works=self.record,
        )

    def report(self):
        """One run of the lane: what it reported but the apps that are down, which `downs` holds,
        and those that are back, which `backs` holds.
        The work it started, if any, is the flow's work."""
        reported = self.lane.report(self.now)
        self.downs = [each for each in reported if isinstance(each, AppDown)]
        self.backs = [each for each in reported if isinstance(each, AppBack)]
        reports = tuple(
            each for each in reported if not isinstance(each, AppDown | AppBack | OnAgain)
        )
        for each in reports:
            if each.answer is not None and each.answer.work is not None:
                self.work = each.answer.work
        return reports

    def later(self, **delta):
        self.now += timedelta(**delta)

    def stands(self, *entries, kind="a security patch", stage=Stage.RELEASE):
        """A work of the member's, of `kind`, standing at `stage`, with `entries` after it got
        there. Gives its name."""
        opening = Happened(
            **self._at(Stage.INTAKE),
            client=NAME.client,
            member=NAME.name,
            fact="a fact of member-a",
            kind=kind,
        )
        for entry in (opening, Moved(**self._at(stage)), *entries):
            self.record.add(entry)
        return STANDING

    def _at(self, stage):
        by = self.module_actor if stage is Stage.INTAKE else self.instance
        return {"work": STANDING, "stage": stage, "round": 1, "by": by, "at": self.now}

    def asks(self, name="the write", stage=Stage.RELEASE):
        call = ModuleCall(name=name, ask="{}", module="module-1", may_act_on=(NAME.name,))
        return Called(**self._at(stage), call=call)

    def answers(self, name="the write", stage=Stage.RELEASE):
        by = self.module_actor
        reply = Reply(by=by, data="a reply")
        return Replied(**{**self._at(stage), "by": by}, call_name=name, reply=reply)

    def is_stuck(self, name="the write", stage=Stage.RELEASE):
        return Stuck(**self._at(stage), call_name=name)

    def is_held(self):
        return Held(**self._at(Stage.WATCH_AND_REPORT), commit=BEFORE)

    def works(self):
        return self.record.works()

    def line_at(self, stage, round=1):
        return next(
            entry
            for entry in self.of(StageLine)
            if (entry.work, entry.stage, entry.round) == (self.work, stage, round)
        )


@pytest.fixture
def flow():
    return RestartFlow()
