"""Work a reported fact starts, at Propose: its `Happened` and `Reported` as Intake stores them, the
member's record and the member's version limits as readers, the member's held updates read from the
flow's own record, and made-up declared kinds of fact and proposal texts."""

from dataclasses import replace

import pytest

from sds.intake.change_requests import CHANGE_REQUESTS
from sds.intake.kinds_of_fact import KindOfFact
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.people import Client, Member
from sds.members_and_directives.version_limits import VersionLimit
from sds.orchestrator.entries import Happened, Outcome
from sds.orchestrator.held_updates import HeldUpdatesOnTheRecord
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.propose.proposal_texts import DependencyValues, ProposalText, ProposalTexts
from sds.propose.stage import ProposeStage
from sds.propose.what_it_may_touch import ItemKind
from sds.record.member_entries import MemberName, Reported
from tests.orchestrator.conftest import Flow, InMemoryRecord

CLIENT = "client-1"
MEMBER = "member-1"
FACT = "library release 1"
KIND_OF_FACT = "test library release"
CHANGE = "test routine update"
VALUES = (("library", "fastjson"), ("version", "2.4.1"))
THE_MEMBER = Member(MEMBER, Client(CLIENT, "a login at the client's identity provider"))

# A dependency update's values. Made up and distinctive, so a reason or entry that repeated one
# would be found.
NAME = "dep-zq31"
OLD = "7.31.4-zq"
NEW = "8.0.0-zq"
VALUE_NAMES = ("library", "from", "to")
NAMED = DependencyValues(name="library", old="from", new="to")


def secret_shaped():
    """A GitHub token's shape, built at run time so no file holds one."""
    return "ghp_" + "".join(chr(ord("a") + (n * 7) % 26) for n in range(36))


def never_run(values):
    raise AssertionError("the kind of fact's rule is never run at Propose")


def may_touch(values):
    return (
        (ItemKind.FILE_PATH, "pyproject.toml"),
        (ItemKind.SETTING, f"{values['library']} version"),
    )


KIND = KindOfFact(name=KIND_OF_FACT, values=("library", "version"), rule=never_run)
TEXT = ProposalText(
    fact=KIND_OF_FACT,
    change=CHANGE,
    restatement="Update $library to ${version}.",
    what_would_change="The pin of $library moves to $version.",
    what_the_client_sees="$library at $version.",
    may_touch=may_touch,
)


class MemberReader:
    """The member's record, read only: the conveyor never adds to it."""

    def __init__(self, *kept):
        self.kept = list(kept)
        self.read = []

    def entries(self, member):
        self.read.append(member)
        return tuple(entry for entry in self.kept if entry.member == member)

    def add(self, entry):
        raise AssertionError("the conveyor never adds to the member's record")


class RaisingReader(MemberReader):
    def entries(self, member):
        raise ConnectionError("a secret-free but private detail")


class LimitsReader:
    """The member's version limits, read only. It gives back `member`, the work's unless a test
    says otherwise, with the limits it holds."""

    def __init__(self, *kept, member: object = THE_MEMBER):
        self.kept = kept
        self.member = member
        self.read = []

    def limits(self, member):
        self.read.append(member)
        return (self.member, self.kept)


class RaisingLimits(LimitsReader):
    def __init__(self, message):
        super().__init__()
        self.message = message

    def limits(self, member):
        self.read.append(member)
        raise ConnectionError(self.message)


def below(version, dependency=NAME, member=THE_MEMBER):
    return VersionLimit(member=member, dependency=dependency, below=version)


class FactFlow(Flow):
    """A flow whose work a reported fact started, with Propose's stage and what the conveyor needs
    to write its version joined. Its record lists every work, so the held updates are read from it:
    in memory, unless a test gives a record of its own."""

    def __init__(self, record=None):
        super().__init__()
        self.change_requests = CHANGE_REQUESTS
        self.record = InMemoryRecord() if record is None else record
        self.stages[Stage.INTAKE].script = lambda given: Returned(
            Outcome.DONE, "a fact started the work", facts=(DOOR.said(Door.SOMETHING_HAPPENED),)
        )
        self.happened = Happened(
            work=self.work,
            stage=Stage.INTAKE,
            round=1,
            by=self.module_actor,
            at=self.now,
            client=CLIENT,
            member=MEMBER,
            fact=FACT,
            kind=CHANGE,
        )
        self.record.add(self.happened)
        self.members = MemberReader(reported())
        self.facts = Declared("kind of fact", (KIND,))
        self.texts = ProposalTexts((TEXT,))
        self.version_limits = LimitsReader()
        self.held_updates = HeldUpdatesOnTheRecord(self.record)

    @property
    def orchestrator(self):
        plain = super().orchestrator
        return replace(
            plain,
            stages={**plain.stages, Stage.PROPOSE: ProposeStage()},
            members=self.members,
            facts=self.facts,
            texts=self.texts,
            version_limits=self.version_limits,
            held_updates=self.held_updates,
        )


def reported(**changed):
    given = {
        "member": MemberName(client=CLIENT, name=MEMBER),
        "by": Flow.module_actor,
        "at": Flow.start,
        "fact": FACT,
        "happened": "a library released a version",
        "kind": KIND_OF_FACT,
        "values": VALUES,
    }
    return Reported(**(given | changed))


def with_dependency(flow, names=NAMED, values=(NAME, OLD, NEW)):
    """A kind of fact with three values, reported with `values`, and a text that names `names`."""
    flow.facts = Declared("kind of fact", (replace(KIND, values=VALUE_NAMES),))
    flow.members = MemberReader(reported(values=tuple(zip(VALUE_NAMES, values, strict=True))))
    flow.texts = ProposalTexts(
        (
            replace(
                TEXT,
                restatement="Update $library.",
                what_would_change="A pin moves.",
                what_the_client_sees="$library moves.",
                dependency=names,
            ),
        )
    )


@pytest.fixture
def fact_flow():
    """At Propose, with the stage not yet run."""
    flow = FactFlow()
    flow.run_to(Stage.PROPOSE)
    return flow
