"""A rotation end to end: the conveyor with every real stage, and the secret store station with the
rotation joined over the made-up world of `tests.identity_and_secrets.rotation.conftest`."""

from datetime import UTC, datetime
from typing import cast

import pytest

from sds.decide.stage import DecideStage
from sds.identity_and_secrets.landlord_replies import MODULE
from sds.intake.answers import Taken
from sds.intake.change_requests import CHANGE_REQUESTS
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.intake.stage import IntakeStage
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.secret_store.station import SecretStoreStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Called, Retried, StageLine, WhyRotate
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from sds.propose.stage import ProposeStage
from sds.release.stage import ReleaseStage
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.stage import VerifyStage
from sds.watch_and_report.stage import WatchAndReportStage
from tests.identity_and_secrets.rotation.conftest import SECRET
from tests.identity_and_secrets.rotation.conftest import client as client
from tests.identity_and_secrets.rotation.conftest import world as world
from tests.make.stage.conftest import STAGE as MAKE
from tests.orchestrator.conftest import Flow, InMemoryRecord

NOW = datetime(2026, 12, 16, 12, tzinfo=UTC)
WARDEN = Actor(ActorKind.WARDEN, "a made-up Warden")
STORE_MODULE = Actor(ActorKind.MODULE, "the secret store module")


class NoLandlord:
    """The landlord caller's asks, none of which a rotation's station asks it: the rotation holds
    its own place ask."""

    def _never(self, *args, **kwargs):
        raise AssertionError("a rotation's step asked the landlord caller")

    deploy = set_variable = start_launch = run_in_launch = close_network = _never
    remove_launch = github_token = read_out = write_files = place_secret = _never


class RotationFlow(Flow):
    """The conveyor with the real stages, and the work a secret's fact started."""

    def __init__(self, world):
        super().__init__()
        self.change_requests = CHANGE_REQUESTS
        self.world = world
        self.record = InMemoryRecord()
        self.now = NOW
        self.make_parts = None
        station = SecretStoreStation(
            STORE_MODULE, NoLandlord(), clock=lambda: NOW, rotation=world.rotations
        )
        self.modules = {MODULE: station}
        stages = {
            Stage.INTAKE: IntakeStage(),
            Stage.PROPOSE: ProposeStage(),
            Stage.DECIDE: DecideStage(kinds=frozenset(KINDS_OF_CHANGE)),
            Stage.MAKE: MAKE,
            Stage.VERIFY: VerifyStage(kind_checks=KIND_CHECKS),
            Stage.RELEASE: ReleaseStage(),
            Stage.WATCH_AND_REPORT: WatchAndReportStage(),
        }
        self.joined.update({stage: cast(StageContract, run) for stage, run in stages.items()})

    def report(self, why, fact="found in a made-up log"):
        """The fact, through Intake's door for a secret to rotate. Gives Intake's answer."""
        answer = a_secret_to_rotate(
            self.record,
            self.world.vault.client,
            RotationFact(
                client=self.world.vault.client.name,
                secret=SECRET,
                why=why,
                fact=fact,
                by=STORE_MODULE,
                at=NOW,
            ),
        )
        if answer.taken is Taken.STORED:
            self.work = answer.work
        return answer

    def step_until(self, there):
        """Step until `there()` is true."""
        for _ in range(200):
            if there():
                return
            self.step()
        raise AssertionError("the work never got there")

    def asked_for(self, step):
        """Whether the record holds the first ask of a rotation's step."""
        return any(each.name == step.value for each in self.of(Called))

    @property
    def stands(self):
        assert self.work is not None
        place = where_it_stands(self.work, self.record.entries(self.work))
        assert place is not None
        return place

    def line_at(self, stage, round=1):
        return next(
            entry
            for entry in self.of(StageLine)
            if (entry.work, entry.stage, entry.round) == (self.work, stage, round)
        )


@pytest.fixture
def flow(world):
    return RotationFlow(world)


@pytest.fixture
def exposed(flow):
    flow.report(WhyRotate.EXPOSED)
    return flow


@pytest.fixture
def retried():
    """The Warden's retry of a work waiting at Release: it names the latest reply there."""

    def retry(flow):
        replied = flow.stands.replied
        flow.record.add(
            Retried(
                work=flow.work,
                stage=replied.stage,
                round=replied.round,
                by=WARDEN,
                at=flow.now,
                call_name=replied.call_name,
            )
        )

    return retry
