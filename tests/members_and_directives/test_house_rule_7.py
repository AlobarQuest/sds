"""House rule 7, end to end: a known vulnerability in a member's npm dependency, reported from the
registry's advisory data, starts a security patch; Propose's version is the module's; Decide
approves it under house rule 7, a machine's approval, whatever the client's directives (rules 2 and
31). With no fix published, Propose writes no version, and its stop is raised to the Warden.
Verify's kind check passes the approved fix, and a candidate still in the vulnerable range fails."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from sds.checks.result import Answer, Result
from sds.decide.stage import DecideStage
from sds.instance.alarm import Condition, condition_of
from sds.intake.answers import Taken
from sds.intake.change_requests import CHANGE_REQUESTS
from sds.intake.kinds_of_fact import KINDS_OF_FACT
from sds.intake.npm_reports import KnownVulnerability, NpmReport
from sds.intake.npm_texts import NPM_TEXTS
from sds.intake.npm_updates import NpmReporter
from sds.intake.stage import IntakeStage
from sds.make.candidate import Candidate
from sds.members_and_directives.coverage import Known
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import Directive
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.members_and_directives.kinds_of_change import (
    HOUSE_RULE_KINDS,
    KINDS_OF_CHANGE,
    SECURITY_PATCH,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.members_and_directives.version_limits import ReadsVersionLimits, VersionLimit
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.installed import Installed, LockedDependency
from sds.modules.npm_registry.advisories import NO_ADVISORY, Vulnerability
from sds.modules.npm_registry.reader import Latest, LatestAnswer
from sds.modules.toolchain.npm import MembersDependencies
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Proposed, StageLine, Stopped
from sds.orchestrator.held_updates import HeldUpdate, HeldUpdatesOnTheRecord
from sds.orchestrator.kind_of_work import (
    APPROVED_BY,
    THE_CLIENT_IS_TOLD,
    WHY_PROPOSE_ENDS_THE_WORK,
    Approval,
    TheClientIsTold,
    WhyProposeEndsTheWork,
)
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from sds.propose.dependency import Dependency
from sds.propose.from_a_fact import NotBuilt
from sds.propose.stage import ProposeStage
from sds.record.member_entries import MemberName
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.dependency_move import checked
from sds.verify.kind_check import check_kind
from tests.orchestrator.conftest import Flow, InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
CLIENT = Client(name="client-a", identification="a passkey")
MEMBER = Member(name="member-a", client=CLIENT)


class OneDependency:
    def npm_members(self):
        return (MemberName.of(MEMBER),)

    def update(self, member):
        return FeatureInForce(FeatureIs.ON)

    def installed(self, member):
        locked = frozenset({LockedDependency("lodash", "4.17.20")})
        return MembersDependencies(Installed(direct={"lodash": "4.17.20"}, locked=locked), {})


class Registry:
    """At its latest release, with one known vulnerability whose fix is 4.17.21."""

    def latest(self, name):
        return LatestAnswer(Latest.THE_VERSION, "4.17.20")

    def advisories(self, batch):
        found = Vulnerability.of(("1096302",), "<4.17.21", "high")
        return dict.fromkeys(batch.dependencies, found)

    def fix(self, name, installed, vulnerable):
        return "4.17.21"


class Clear:
    def ask(self, stage):
        return Switch.CLEAR


class Reads:
    def __init__(self, known):
        self.known = known

    def read(self, client, member):
        return MEMBER, self.known


class Limits:
    """The member's version limits."""

    def __init__(self, kept):
        self.kept = tuple(kept)

    def limits(self, member):
        return MEMBER, self.kept


class HouseRule7Flow(Flow):
    """The conveyor with the real Intake, Propose, and Decide stages, and the work the npm reporter
    started from the made-up registry's known vulnerability. `told` is what else it reported."""

    def __init__(self, known, limits=(), registry=None, held=None):
        super().__init__()
        self.change_requests = CHANGE_REQUESTS
        self.record = InMemoryRecord()
        self.member_record = InMemoryMemberRecord()
        reporter = NpmReporter(
            dependencies=OneDependency(),
            registry=registry or Registry(),
            record=self.member_record,
            works=self.record,
            members=lambda: Portfolio(CLIENT, [MEMBER]),
            stop=Clear(),
            every=timedelta(hours=6),
        )
        report, *self.told = reporter.report(NOW)
        assert isinstance(report, NpmReport)
        assert report.answer.taken is Taken.STORED
        self.work = report.answer.work
        self.version_limits: ReadsVersionLimits = Limits(limits)
        self.held = held
        self.decide = DecideStage(kinds=frozenset(KINDS_OF_CHANGE), reads=Reads(known))

    @property
    def orchestrator(self):
        plain = super().orchestrator
        return replace(
            plain,
            stages={
                **plain.stages,
                Stage.INTAKE: IntakeStage(),
                Stage.PROPOSE: ProposeStage(),
                Stage.DECIDE: self.decide,
            },
            members=self.member_record,
            facts=KINDS_OF_FACT,
            texts=NPM_TEXTS,
            version_limits=self.version_limits,
            held_updates=HeldUpdatesOnTheRecord(self.record) if self.held is None else self.held,
        )

    def of(self, kind):
        return [entry for entry in self.record.entries(self.work) if type(entry) is kind]

    def line_at(self, stage):
        """The stage's line, once the work has run through it."""
        for _ in range(20):
            lines = [entry for entry in self.of(StageLine) if entry.stage is stage]
            if lines:
                return lines[-1]
            self.step()
        raise AssertionError(f"no line at {stage.value}")


def known_with(directives=()):
    return Known(directives=tuple(directives), house_rule_kinds=HOUSE_RULE_KINDS, turned_off=())


def test_house_rule_7_a_known_vulnerability_proposes_its_patch_by_the_module():
    flow = HouseRule7Flow(known_with())
    assert flow.told == []
    assert flow.line_at(Stage.PROPOSE).outcome is Outcome.DONE
    [proposed] = flow.of(Proposed)
    assert proposed.by.kind is ActorKind.MODULE
    assert proposed.version.kind == SECURITY_PATCH.name
    assert proposed.version.dependency == Dependency(name="lodash", old="4.17.20", new="4.17.21")
    assert "1096302" in proposed.version.restatement


@pytest.mark.parametrize("directives", ["none", "only for an update"])
def test_house_rule_7_decide_approves_the_patch_whatever_the_clients_directives(directives):
    given = (
        ()
        if directives == "none"
        else (Directive(MEMBER, WITHIN_ITS_MAJOR_VERSION.name, Declared("kind", KINDS_OF_CHANGE)),)
    )
    flow = HouseRule7Flow(known_with(given))
    line = flow.line_at(Stage.DECIDE)
    assert line.outcome is Outcome.DONE
    assert line.facts == (APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    assert "house rule 7" in line.line
    assert flow.person.placed == []


def test_house_rule_7_no_known_vulnerability_starts_no_patch():
    class Safe(Registry):
        def advisories(self, batch):
            return dict.fromkeys(batch.dependencies, NO_ADVISORY)

    works = InMemoryRecord()
    reporter = NpmReporter(
        dependencies=OneDependency(),
        registry=Safe(),
        record=InMemoryMemberRecord(),
        works=works,
        members=lambda: Portfolio(CLIENT, [MEMBER]),
        stop=Clear(),
        every=timedelta(hours=6),
    )
    assert reporter.report(NOW) == ()
    assert works.kept == []


def test_house_rule_7_with_no_fix_published_propose_writes_nothing_and_its_stop_says_so():
    class NoFix(Registry):
        def fix(self, name, installed, vulnerable):
            return None

    flow = HouseRule7Flow(known_with(), registry=NoFix())
    [told] = flow.told
    assert type(told) is KnownVulnerability
    assert told.no_fix_published
    steps = [flow.step() for _ in range(4)]
    assert flow.of(Proposed) == []
    [stopped] = flow.of(Stopped)
    assert stopped.stage is Stage.PROPOSE
    assert NotBuilt.NO_NEW_VERSION.value in stopped.reason
    [stop] = [step for step in steps if step.kind is StepKind.STOPPED]
    assert condition_of(stop) is Condition.STOPPED


def approved_version():
    flow = HouseRule7Flow(known_with())
    flow.line_at(Stage.DECIDE)
    [proposed] = flow.of(Proposed)
    assert proposed.version.dependency is not None
    return proposed.version, proposed.version.dependency


def locked(version):
    return GitHubAnswer("the lock file", Read.THE_ANSWER, version)


def test_house_rule_7_verify_passes_a_candidate_that_locks_the_approved_fix():
    version, dependency = approved_version()
    candidate = Candidate(commit="a" * 40, base="b" * 40)
    kind = check_kind(version, candidate, KIND_CHECKS)
    assert type(kind) is Result
    assert kind.answer is Answer.PASSED
    moves = checked(dependency, locked("4.17.20"), locked("4.17.21"))
    assert [result.answer for result in moves] == [Answer.PASSED, Answer.PASSED]


def test_house_rule_7_a_candidate_still_in_the_vulnerable_range_fails_verify():
    version, dependency = approved_version()
    [_, commit] = checked(dependency, locked("4.17.20"), locked("4.17.20-patched.1"))
    assert commit.answer is Answer.FAILED
    in_range = replace(version, dependency=replace(dependency, new="4.17.20-patched.1"))
    kind = check_kind(in_range, Candidate(commit="a" * 40, base="b" * 40), KIND_CHECKS)
    assert type(kind) is Result
    assert kind.answer is Answer.FAILED


def below(version):
    return VersionLimit(member=MEMBER, dependency="lodash", below=version)


def test_house_rule_7_a_version_limit_doesnt_stop_the_patch_and_the_record_tells_the_client():
    flow = HouseRule7Flow(known_with(), limits=(below("4.17.21"),))
    line = flow.line_at(Stage.PROPOSE)
    assert line.outcome is Outcome.DONE
    told = TheClientIsTold.PAST_THE_VERSION_LIMIT
    assert THE_CLIENT_IS_TOLD.read(line.facts) is told
    assert "the client is told" in line.line
    assert [proposed.number for proposed in flow.of(Proposed)] == [1]
    assert APPROVED_BY.read(flow.line_at(Stage.DECIDE).facts) is Approval.A_HOUSE_RULE


def test_house_rule_7_a_limit_the_patch_isnt_past_tells_the_client_nothing():
    flow = HouseRule7Flow(known_with(), limits=(below("5.0.0"),))
    assert flow.line_at(Stage.PROPOSE).facts == ()


class Holds:
    """A standing hold on this work's own update of lodash to 4.17.21."""

    def __init__(self, flow):
        self.flow = flow

    def held_updates(self, member):
        return (HeldUpdate(work=self.flow.work, round=1, dependency="lodash", new="4.17.21"),)


def test_house_rule_7_a_hold_on_that_dependency_and_version_still_stops_the_patch():
    flow = HouseRule7Flow(known_with(), limits=(below("4.17.21"),))
    flow.held = Holds(flow)
    line = flow.line_at(Stage.PROPOSE)
    assert line.outcome is Outcome.NOTHING_NEEDED
    held = WhyProposeEndsTheWork.THE_UPDATE_IS_HELD
    assert WHY_PROPOSE_ENDS_THE_WORK.read(line.facts) is held
    assert flow.of(Proposed) == []
