"""Verify joined to the conveyor, with Make unjoined: scripted stages up to Make, a proposal
version and a candidate built by hand, and the GitHub module's station replying through the call's
contract.

The flow is `tests/orchestrator/conftest.py`'s. The kinds of change and their check are made up
here, as `tests/verify/` makes up its own: which kinds SDS's code declares isn't settled.
"""

from dataclasses import dataclass, field

import pytest

from sds.checks.run_check import Found
from sds.make.candidate import Candidate
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, MODULE, asked, reply
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Called, Made, Outcome, Proposed, Replied, StageLine
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify.kind_check import KindCheck, KindChecks
from sds.verify.stage import FILES_READ, CouldntCheckError, VerifyStage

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


def version(kind=None, may_touch=MAY_TOUCH):
    return ProposalVersion(
        restatement="Show prices on the menu.",
        what_would_change="The menu page.",
        may_touch=may_touch,
        client="client-1",
        member="member-1",
        what_the_client_sees="Prices on the menu.",
        kind=kind,
    )


def files_answer(paths, base=BASE, commit=COMMIT):
    """The module's reply text: the files read of `base` and `commit`, with `paths`."""
    return reply(base, commit, GitHubAnswer(ASKED, Read.THE_ANSWER, frozenset(paths)))


def candidate(commit=COMMIT, base=BASE, statement=()):
    return Candidate(commit=commit, base=base, statement=statement)


@dataclass
class KindsCheck:
    """The made-up kind's check: reports what it's told to, and keeps each candidate it's given."""

    found: Found = field(default_factory=lambda: Found(1, "made-up things"))
    seen: list[Candidate] = field(default_factory=list)

    def __call__(self, version, candidate):
        self.seen.append(candidate)
        return self.found


class Verifying:
    """The flow, with what the GitHub module's station replies: `read` for any ask, or the files
    read of the ask's own base and commit with `paths`."""

    def __init__(self, flow, door):
        self.flow = flow
        self.door = door
        self.kinds_check = KindsCheck()
        self.paths = frozenset({APPROVED_FILE})
        self.read = None
        flow.modules[MODULE] = flow.module
        flow.module.script = self.files_read
        flow.stages[Stage.VERIFY] = VerifyStage(
            kind_checks=KindChecks(KINDS, [KindCheck(KIND, self.kinds_check)])
        )
        if door is Door.SOMETHING_HAPPENED:
            flow.stages[Stage.INTAKE].script = lambda given: Returned(
                Outcome.DONE, "it came in", facts=(DOOR.said(door),)
            )

    def files_read(self, placed):
        if self.read is not None:
            return Reply(by=self.flow.module_actor, data=self.read)
        base, commit = asked(placed.call.ask)
        answer = GitHubAnswer(ASKED, Read.THE_ANSWER, self.paths)
        return Reply(by=self.flow.module_actor, data=reply(base, commit, answer))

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
            version=version(kind if by_a_module else None, may_touch),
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
        return [
            entry
            for entry in self.flow.of(Called)
            if entry.stage is Stage.VERIFY and entry.name == FILES_READ
        ]

    def replies(self):
        return [entry for entry in self.flow.of(Replied) if entry.stage is Stage.VERIFY]

    def to_the_check(self, made_candidate=None, may_touch=MAY_TOUCH, kind=KIND.name):
        """Step until the files read's reply is kept, and Verify's stage hasn't run on it."""
        flow = self.to_verify(made_candidate, may_touch, kind)
        flow.step()
        flow.step()
        assert len(self.replies()) == 1
        return flow


@pytest.fixture
def verifying(flow):
    """Work that something happened to start, at the door that SDS's check accepts."""
    return Verifying(flow, Door.SOMETHING_HAPPENED)


@pytest.fixture
def asked_for(flow):
    """Work a person at the client asked for, which waits for their acceptance."""
    return Verifying(flow, Door.SOMEONE_ASKED)
