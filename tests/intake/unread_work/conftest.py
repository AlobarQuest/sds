"""Three members of one client, one of whose works can't be read, and the lanes and the conveyor
over them. Nothing here is real, and nothing reaches the network."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.intake.backup_lane import BackupLane
from sds.members_and_directives.footprint import Databases, Deploys
from sds.members_and_directives.people import Member, Portfolio
from sds.orchestrator.beside_a_restart import why_it_waits
from sds.orchestrator.entries import Happened, Moved
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from tests.members_and_directives.restart.conftest import CLIENT, FAILED, RestartFlow
from tests.orchestrator.conftest import InMemoryRecord

MEMBERS = tuple(Member(name=f"member-{letter}", client=CLIENT) for letter in "abc")
A, B, C = (MemberName.of(member) for member in MEMBERS)
UNREAD = "a work that can't be read"


class RecordWithAnUnreadWork(InMemoryRecord):
    """A record whose work `UNREAD` holds an entry that can't be read, and whose opening can't be
    either with `whose` False."""

    whose = True

    def entries(self, work):
        if work == UNREAD:
            raise UnreadableEntryError("zz-a-row-said")
        return super().entries(work)

    def opening(self, work):
        if work == UNREAD and not self.whose:
            raise UnreadableEntryError("zz-a-row-said")
        return super().opening(work)


class Footprints:
    def release_part(self, member):
        its = next(each for each in MEMBERS if MemberName.of(each) == member)
        return its, Deploys(
            member=its,
            app=f"{its.name}-app",
            running_commit_host=f"{its.name}.example.test",
            running_commit_path="/version",
            health_host=f"{its.name}.example.test",
            health_path="/health",
        )

    def databases(self, member):
        its = next(each for each in MEMBERS if MemberName.of(each) == member)
        return its, Databases(its, (f"{its.name}-db",))


class ThreeMembers(RestartFlow):
    """Every member's app is down, every member's backup is due, and `UNREAD` is member B's."""

    def __init__(self):
        super().__init__()
        self.record = RecordWithAnUnreadWork()
        self.adds(UNREAD, B)
        self.lane = self.a_lane(
            members=lambda: Portfolio(CLIENT, list(MEMBERS)),
            parts=Footprints(),
            health=lambda host, path: FAILED,
        )
        self.backups = BackupLane(
            members=lambda: Portfolio(CLIENT, list(MEMBERS)),
            databases=Footprints(),
            record=self.member_record,
            works=self.record,
            stop=self.stop,
            off=frozenset(),
            at=0,
            grace=timedelta(hours=2),
        )

    @property
    def orchestrator(self):
        return replace(super().orchestrator, release_parts=Footprints())

    def adds(self, work, member, kind="a security patch", stage=Stage.RELEASE):
        at = {"work": work, "round": 1, "at": self.now}
        self.record.add(
            Happened(
                **at,
                stage=Stage.INTAKE,
                by=self.module_actor,
                client=member.client,
                member=member.name,
                fact=f"the fact of {work}",
                kind=kind,
            )
        )
        self.record.add(Moved(**at, stage=stage, by=self.instance))
        return work

    def why_waits(self, work):
        """Why the work waits beside a restart or a deploy, or None."""
        entries = self.record.entries(work)
        return why_it_waits(work, entries, self.record, self.limits, self.now)

    def started(self, kind):
        """The members whose work of `kind` a lane started, in order."""
        return [
            entry.member
            for entry in self.of(Happened)
            if entry.kind == kind.name and entry.work != UNREAD
        ]


@pytest.fixture
def flow():
    return ThreeMembers()
