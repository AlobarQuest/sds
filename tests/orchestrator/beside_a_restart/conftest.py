"""The flow with two works of one member placed by hand at a stage, and the record's list of works
joined, for the wait at Release beside a restart. Each work's first entry is a fact's, of the kind
of change it names, so none is moved by the scripted stages before Release."""

from dataclasses import replace

import pytest

from sds.members_and_directives.footprint import Deploys
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Happened, Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import Flow, InMemoryRecord

MEMBER = "member-1"
CLIENT = "client-1"
RESTART_WORK = "restart-1"
DEPLOY_WORK = "deploy-1"
DEPLOY = "a security patch"
APP_DOWN = RESTART.name
DUMP = BACKUP.name


class Parts:
    def release_part(self, member):
        asked = Member(member.name, Client(member.client, "made-up identification"))
        return asked, Deploys(
            member=asked,
            app="app-1",
            running_commit_host="app.example.test",
            running_commit_path="/version",
            health_host="app.example.test",
            health_path="/health",
        )


class BesideFlow(Flow):
    """`Flow`, with the record's list of works and the member's Release part joined."""

    def __init__(self):
        super().__init__()
        self.record = InMemoryRecord()
        self.works = self.record

    @property
    def orchestrator(self):
        return replace(super().orchestrator, works=self.works, release_parts=Parts())

    def at(self, work, kind, stage, member=MEMBER):
        """The work, a fact's of `kind`, moved to `stage` in round 1."""
        self.record.add(
            Happened(
                work=work,
                stage=Stage.INTAKE,
                round=1,
                by=self.module_actor,
                at=self.now,
                client=CLIENT,
                member=member,
                fact=f"the fact of {work}",
                kind=kind,
            )
        )
        self.record.add(Moved(work=work, stage=stage, round=1, by=self.instance, at=self.now))

    def asks(self, work):
        """The work's first ask at Release, in round 1."""
        self.record.add(
            Called(
                work=work,
                stage=Stage.RELEASE,
                round=1,
                by=self.instance,
                at=self.now,
                call=ModuleCall(
                    name="an ask of the module", ask="{}", module="module-1", may_act_on=(MEMBER,)
                ),
            )
        )

    def step_of(self, work):
        return self.orchestrator.step(work, self.now)

    def released(self, work):
        """Whether Release ran for `work`."""
        return any(given.work == work for given in self.stages[Stage.RELEASE].given)


@pytest.fixture
def flow():
    return BesideFlow()
