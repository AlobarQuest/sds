"""The flow with two works of one member placed by hand at a stage, and the record's list of works
joined, for the wait at Release beside a restart. Each work's first entry is a fact's, of the kind
of change it names, so none is moved by the scripted stages before Release."""

from dataclasses import replace

import pytest

from sds.members_and_directives.footprint import Deploys
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.beside_a_restart import why_a_rollback_waits
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Happened, Moved, Replied, Retried, Stuck
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import Flow, InMemoryRecord

MEMBER = "member-1"
CLIENT = "client-1"
RESTART_WORK = "restart-1"
DEPLOY_WORK = "deploy-1"
DEPLOY = "a security patch"
APP_DOWN = RESTART.name
DUMP = BACKUP.name
ASK = "an ask of the module"


def an_ask(name=ASK):
    return ModuleCall(name=name, ask="{}", module="module-1", may_act_on=(MEMBER,))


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
    """`Flow`, with the record's list of works and the member's Release part joined. Release asks
    one call, and then is done."""

    def __init__(self):
        super().__init__()
        self.record = InMemoryRecord()
        self.works = self.record
        self.stages[Stage.RELEASE].calls_then_done(an_ask())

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

    def asks(self, work, name=ASK):
        """The work's ask at Release, in round 1."""
        self.record.add(
            Called(
                work=work,
                stage=Stage.RELEASE,
                round=1,
                by=self.instance,
                at=self.now,
                call=an_ask(name),
            )
        )

    def is_stuck(self, work):
        """The ask's reply, and the work stuck on it."""
        at = {"work": work, "stage": Stage.RELEASE, "round": 1, "at": self.now}
        reply = Reply(by=self.module_actor, data="a refusal")
        self.record.add(Replied(**at, by=self.module_actor, call_name=ASK, reply=reply))
        self.record.add(Stuck(**at, by=self.instance, call_name=ASK))

    def retries(self, work):
        """The Warden's retry of the stuck work."""
        at = {"work": work, "stage": Stage.RELEASE, "round": 1, "at": self.now}
        self.record.add(Retried(**at, by=self.warden, call_name=ASK))

    def why_the_rollback_waits(self, work):
        entries = self.record.entries(work)
        return why_a_rollback_waits(work, entries, self.record, self.limits, self.now)

    def step_of(self, work):
        return self.orchestrator.step(work, self.now)

    def released(self, work):
        """Whether Release ran for `work`."""
        return any(given.work == work for given in self.stages[Stage.RELEASE].given)


@pytest.fixture
def flow():
    return BesideFlow()
