"""Verify joined to the conveyor, with Make unjoined: scripted stages up to Make, a proposal
version and a candidate built by hand, and the GitHub module's station replying through the call's
contract.

The flow is `tests/orchestrator/conftest.py`'s. The kinds of change and their check are made up
here for `verifying` and `asked_for`, as `tests/verify/` makes up its own. `updating` is a
dependency update, with SDS's own kinds of change and their checks.

The station answers each try of a call (`this_round.try_name`) and raises on any other name. A
try whose number is in `read_by_try`, `locked_by_try`, `checks_by_try`, or `scripts_by_try` gets
that text, or no reply for None; every other try gets `read`, `locked`, `checks`, or `scripts`, or
the read of the ask's own commits. The member's checks pass and the scripts don't differ unless a
test says otherwise.
"""

from dataclasses import dataclass, field

import pytest

from sds.checks.run_check import Found
from sds.make.candidate import Candidate
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.checks.result import Answer
from sds.modules.github import locked_version_call, member_checks_call, scripts_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, MODULE, asked, reply
from sds.modules.github.locked_version_call import ASKED_AT_BASE, ASKED_AT_COMMIT
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Called, Made, Outcome, Proposed, Replied, StageLine
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_name
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import ProposalVersion
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.dependency_move import LOCKED_VERSIONS
from sds.verify.kind_check import KindCheck, KindChecks
from sds.verify.stage import (
    FILES_READ,
    MEMBER_CHECKS,
    SCRIPTS_READ,
    CouldntCheckError,
    VerifyStage,
)

APPROVED_FILE = "app/menu.py"
APPROVED_SETTING = "PAGE_SIZE"
OFF_FILE = "app/billing.py"
OFF_SETTING = "BILLING_KEY_NAME"
BASE = "1" * 40
COMMIT = "2" * 40
ROUND_2_BASE = "3" * 40
ROUND_2_COMMIT = "4" * 40

FAILS = Found(1, "made-up things", problems=("the made-up check found a problem",))
COULDNT = Found(1, "made-up things", unchecked=("the made-up check couldn't look",))

KIND = KindOfChange("made-up verified change")
UNCHECKED = KindOfChange("made-up change with no check")
KINDS = Declared("kind of change", [KIND, UNCHECKED])

MAY_TOUCH = WhatItMayTouch(
    ((ItemKind.FILE_PATH, APPROVED_FILE), (ItemKind.SETTING, APPROVED_SETTING))
)

NAME = "left-pad"
OLD = "1.2.3"
NEW = "1.4.0"
UPDATE = Dependency(name=NAME, old=OLD, new=NEW)

REQUIRED = ("lint", "tests")
PASSED = member_checks_call.MemberChecks(Answer.PASSED, REQUIRED)


def version(kind=None, may_touch=MAY_TOUCH, dependency=None):
    """A version with a value for each setting it may touch, so a statement may name any of them."""
    settings = tuple(
        SettingValue(name=item, value="50")
        for kind_of_item, item in may_touch.items
        if kind_of_item is ItemKind.SETTING
    )
    return ProposalVersion(
        restatement="Show prices on the menu.",
        what_would_change="The menu page.",
        may_touch=may_touch,
        client="client-1",
        member="member-1",
        what_the_client_sees="Prices on the menu.",
        kind=kind,
        dependency=dependency,
        settings=settings,
    )


def try_number(known, name):
    """The number of the try of the call named `known` that `name` names. Any other name raises."""
    number = next(
        (number for number in range(1, TRIES + 1) if try_name(known, number) == name), None
    )
    if number is None:
        raise AssertionError("the station has no answer for this call")
    return number


def files_answer(paths, base=BASE, commit=COMMIT):
    """The module's reply text: the files read of `base` and `commit`, with `paths`."""
    return reply(base, commit, GitHubAnswer(ASKED, Read.THE_ANSWER, frozenset(paths)))


def candidate(commit=COMMIT, base=BASE, statement=()):
    return Candidate(commit=commit, base=base, statement=statement)


def checks_answer(checks, commit=COMMIT):
    """The module's reply text: the member's checks at `commit`."""
    return member_checks_call.reply(commit, checks)


def scripts_answer(differ, base=BASE, commit=COMMIT):
    """The module's reply text: the scripts read of `base` and `commit`, `differ` true or false,
    or couldn't check for None."""
    if differ is None:
        read = GitHubAnswer(scripts_call.ASKED, Read.COULDNT_CHECK, reason="made up")
    else:
        read = GitHubAnswer(scripts_call.ASKED, Read.THE_ANSWER, differ)
    return scripts_call.reply(base, commit, read)


def locked_at(at_base: str | Read = OLD, at_commit: str | Read = NEW):
    """A side of the locked version read for each of `at_base` and `at_commit`: the answer with
    that version, or the read's answer itself."""
    sides = []
    for asked_at, read in ((ASKED_AT_BASE, at_base), (ASKED_AT_COMMIT, at_commit)):
        if read is Read.NOT_THERE:
            sides.append(GitHubAnswer(asked_at, read))
        elif read is Read.COULDNT_CHECK:
            sides.append(GitHubAnswer(asked_at, read, reason="made up"))
        else:
            sides.append(GitHubAnswer(asked_at, Read.THE_ANSWER, read))
    return tuple(sides)


def locked_answer(
    at_base: str | Read = OLD, at_commit: str | Read = NEW, name=NAME, base=BASE, commit=COMMIT
):
    """The module's reply text: the locked version read of `name` at `base` and `commit`."""
    return locked_version_call.reply(name, base, commit, *locked_at(at_base, at_commit))


@dataclass
class KindsCheck:
    """The made-up kind's check: reports what it's told to, and keeps each candidate it's given."""

    found: Found = field(default_factory=lambda: Found(1, "made-up things"))
    seen: list[Candidate] = field(default_factory=list)

    def __call__(self, version, candidate):
        self.seen.append(candidate)
        return self.found


class Verifying:
    """The flow, with what the GitHub module's station replies to each call, by its name. To the
    files read: `read`, or the files read of the ask's own base and commit with `paths`. To the
    locked version read: `locked`, or the read of the ask's own name, base, and commit, with
    `at_base` and `at_commit`."""

    def __init__(self, flow, door):
        self.flow = flow
        self.door = door
        self.kinds_check = KindsCheck()
        self.paths = frozenset({APPROVED_FILE})
        self.read = None
        self.read_by_try = {}
        self.dependency = None
        self.locked = None
        self.locked_by_try = {}
        self.at_base, self.at_commit = OLD, NEW
        self.member_checks = PASSED
        self.checks = None
        self.checks_by_try = {}
        self.differ = False
        self.scripts = None
        self.scripts_by_try = {}
        flow.modules[MODULE] = flow.module
        flow.module.script = self.station
        flow.stages[Stage.VERIFY] = VerifyStage(
            kind_checks=KindChecks(KINDS, [KindCheck(KIND, self.kinds_check)])
        )
        if door is Door.SOMETHING_HAPPENED:
            flow.stages[Stage.INTAKE].script = lambda given: Returned(
                Outcome.DONE, "it came in", facts=(DOOR.said(door),)
            )

    def station(self, placed):
        name = placed.call.name
        if name.startswith(FILES_READ):
            return self.files_read(placed, try_number(FILES_READ, name))
        if name.startswith(MEMBER_CHECKS):
            return self.checks_read(placed, try_number(MEMBER_CHECKS, name))
        if name.startswith(SCRIPTS_READ):
            return self.scripts_read(placed, try_number(SCRIPTS_READ, name))
        return self.locked_read(placed, try_number(LOCKED_VERSIONS, name))

    def checks_read(self, placed, number):
        if number in self.checks_by_try:
            return self.reply_of(self.checks_by_try[number])
        if self.checks is not None:
            return self.reply_of(self.checks)
        commit = member_checks_call.asked(placed.call.ask)
        return self.reply_of(member_checks_call.reply(commit, self.member_checks))

    def scripts_read(self, placed, number):
        if number in self.scripts_by_try:
            return self.reply_of(self.scripts_by_try[number])
        if self.scripts is not None:
            return self.reply_of(self.scripts)
        base, commit = scripts_call.asked(placed.call.ask)
        return self.reply_of(scripts_answer(self.differ, base, commit))

    def locked_read(self, placed, number=1):
        if number in self.locked_by_try:
            return self.reply_of(self.locked_by_try[number])
        if self.locked is not None:
            return Reply(by=self.flow.module_actor, data=self.locked)
        name, base, commit = locked_version_call.asked(placed.call.ask)
        sides = locked_at(self.at_base, self.at_commit)
        data = locked_version_call.reply(name, base, commit, *sides)
        return Reply(by=self.flow.module_actor, data=data)

    def files_read(self, placed, number=1):
        if number in self.read_by_try:
            return self.reply_of(self.read_by_try[number])
        if self.read is not None:
            return Reply(by=self.flow.module_actor, data=self.read)
        base, commit = asked(placed.call.ask)
        answer = GitHubAnswer(ASKED, Read.THE_ANSWER, self.paths)
        return Reply(by=self.flow.module_actor, data=reply(base, commit, answer))

    def reply_of(self, data):
        """The module's reply holding `data`, or no reply yet for None."""
        return None if data is None else Reply(by=self.flow.module_actor, data=data)

    def proposed(self, may_touch=MAY_TOUCH, kind=KIND.name):
        """The approved version, at Propose in round 1: the module's, with `kind`, for work that
        something happened to start, and a model's, with no kind, for a request."""
        flow = self.flow
        by_a_module = self.door is Door.SOMETHING_HAPPENED
        return Proposed(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=flow.module_actor if by_a_module else flow.model_actor,
            at=flow.now,
            number=1,
            version=version(kind if by_a_module else None, may_touch, self.dependency),
        )

    def made(self, made_candidate, round=1):
        flow = self.flow
        return Made(
            work=flow.work,
            stage=Stage.MAKE,
            round=round,
            by=flow.module_actor,
            at=flow.now,
            candidate=made_candidate,
        )

    def to_verify(self, made_candidate=None, may_touch=MAY_TOUCH, kind=KIND.name):
        """Step until the work stands at Verify in round 1, with Make's line and the candidate,
        before Verify's stage runs. With `made_candidate` False, no candidate is added."""
        flow = self.flow
        flow.run_to(Stage.PROPOSE)
        flow.record.add(self.proposed(may_touch, kind))
        flow.run_to(Stage.MAKE)
        if made_candidate is not False:
            flow.record.add(self.made(made_candidate or candidate()))
        flow.run_to(Stage.VERIFY)
        return flow

    def raised(self, kind: type[Exception] = CouldntCheckError):
        """The error of `kind` Verify's stage raised in place of an outcome, from the next step,
        which added nothing to the record."""
        kept = list(self.flow.record.kept)
        with pytest.raises(StageRaisedError) as raised:
            self.flow.step()
        cause = raised.value.__cause__
        assert type(cause) is kind
        assert self.flow.record.kept == kept
        return cause

    def outcome(self):
        """Run Verify's stage, and give the outcome of the line it added."""
        assert self.flow.step().kind is StepKind.RAN
        return self.verify_lines()[-1].outcome

    def verify_lines(self):
        return [entry for entry in self.flow.of(StageLine) if entry.stage is Stage.VERIFY]

    def files_calls(self):
        """Each try of the files read, in order."""
        return self.calls_of(FILES_READ)

    def locked_calls(self):
        """Each try of the locked version read, in order."""
        return self.calls_of(LOCKED_VERSIONS)

    def calls_of(self, name):
        tries = {try_name(name, number) for number in range(1, TRIES + 1)}
        return [
            entry
            for entry in self.flow.of(Called)
            if entry.stage is Stage.VERIFY and entry.name in tries
        ]

    def through_the_tries(self):
        """Step through each try after the first, the stage's call and its reply, until `TRIES`
        tries have replies."""
        for _ in range(TRIES - 1):
            assert self.flow.step().kind is StepKind.RAN
            assert self.flow.step().kind is StepKind.REPLIED

    def replies(self):
        return [entry for entry in self.flow.of(Replied) if entry.stage is Stage.VERIFY]

    def checks_calls(self):
        """Each try of the member's checks read, in order."""
        return self.calls_of(MEMBER_CHECKS)

    def scripts_calls(self):
        """Each try of the scripts read, in order."""
        return self.calls_of(SCRIPTS_READ)

    def to_the_check(self, made_candidate=None, may_touch=MAY_TOUCH, kind=KIND.name):
        """Step until the files read's reply and the member's checks read's are kept, and Verify's
        stage hasn't run on them."""
        flow = self.to_verify(made_candidate, may_touch, kind)
        for _ in range(4):
            flow.step()
        assert [entry.name for entry in self.replies()] == [FILES_READ, MEMBER_CHECKS]
        return flow


class Updating(Verifying):
    """A dependency update of `UPDATE`, within its major version: SDS's own kinds of change and
    their checks, and a station that reads the lock file as approved unless told otherwise."""

    def __init__(self, flow):
        super().__init__(flow, Door.SOMETHING_HAPPENED)
        flow.stages[Stage.VERIFY] = VerifyStage(kind_checks=KIND_CHECKS)
        self.dependency = UPDATE

    def to_verify(
        self, made_candidate=None, may_touch=MAY_TOUCH, kind=WITHIN_ITS_MAJOR_VERSION.name
    ):
        return super().to_verify(made_candidate, may_touch, kind)

    def to_the_checks(self, made_candidate=None, kind=WITHIN_ITS_MAJOR_VERSION.name):
        """Step until the three reads' replies are kept, and Verify's stage hasn't run on them."""
        flow = self.to_verify(made_candidate, kind=kind)
        for _ in range(6):
            flow.step()
        names = [entry.name for entry in self.replies()]
        assert names == [FILES_READ, LOCKED_VERSIONS, MEMBER_CHECKS]
        return flow


@pytest.fixture
def updating(flow):
    """A dependency update that something happened to start."""
    return Updating(flow)


@pytest.fixture
def verifying(flow):
    """Work that something happened to start, at the door that SDS's check accepts."""
    return Verifying(flow, Door.SOMETHING_HAPPENED)


@pytest.fixture
def asked_for(flow):
    """Work a person at the client asked for, which waits for their acceptance."""
    return Verifying(flow, Door.SOMEONE_ASKED)
