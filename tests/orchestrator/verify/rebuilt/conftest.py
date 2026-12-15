"""Verify in a round rebuilt because the default branch moved after Verify: the flow of
`tests/orchestrator/verify/conftest.py`, with the GitHub module's station also answering the
same-change comparison.

What happens between Verify's line in one round and Verify in the next is added by hand: the
client's acceptance, or SDS's, Release's failed line, and the next round's Make, so a test can build
any chain of rounds. Verify itself runs on the conveyor.

The station answers each try of the same-change call (`this_round.try_name`): a try whose number is
in `same_by_try` gets that text, or no reply for None; every other try gets `same`, or the
comparison of the ask's own rounds with the answer `compared`.
"""

import pytest

from sds.make.candidate import Candidate
from sds.modules.github import same_change_call
from sds.modules.github.same_change import Compared, SameChange
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import (
    AcceptedAsTheSameChange,
    Made,
    Moved,
    Outcome,
    StageLine,
)
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, Door, WhyReleaseFailed
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.propose.what_it_may_touch import ItemKind
from sds.verify.stage import SAME_CHANGE
from tests.orchestrator.verify.conftest import (
    APPROVED_SETTING,
    ROUND_2_BASE,
    ROUND_2_COMMIT,
    Verifying,
    candidate,
    try_number,
)

MOVED = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)
SECOND = candidate(ROUND_2_COMMIT, ROUND_2_BASE)
THIRD_BASE = "5" * 40
THIRD_COMMIT = "6" * 40
THIRD = candidate(THIRD_COMMIT, THIRD_BASE)
STATEMENT_ONLY = Candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),))


def compared_reply(rounds, answer):
    """The module's reply text: the comparison of `rounds` with `answer`."""
    reason = "made up" if answer is Compared.COULDNT_CHECK else ""
    return same_change_call.reply(rounds, SameChange(answer, reason))


class Rebuilding(Verifying):
    """The flow, with the station answering the same-change comparison too."""

    def __init__(self, flow, door):
        super().__init__(flow, door)
        self.compared = Compared.THE_SAME
        self.same = None
        self.same_by_try = {}

    def station(self, placed):
        name = placed.call.name
        if name.startswith(SAME_CHANGE):
            return self.same_change(placed, try_number(SAME_CHANGE, name))
        return super().station(placed)

    def same_change(self, placed, number):
        if number in self.same_by_try:
            return self.reply_of(self.same_by_try[number])
        if self.same is not None:
            return self.reply_of(self.same)
        rounds = same_change_call.asked(placed.call.ask)
        return self.reply_of(compared_reply(rounds, self.compared))

    def entry(self, kind, stage, round, **fields):
        flow = self.flow
        by = flow.module_actor if kind is Made else flow.instance
        return kind(work=flow.work, stage=stage, round=round, by=by, at=flow.now, **fields)

    def line(self, stage, round, outcome, facts=()):
        return self.entry(StageLine, stage, round, outcome=outcome, line="by hand", facts=facts)

    def rebuild(self, made_candidate, accepted="the client", facts=(MOVED,)):
        """From Verify's line in the latest round, the next round at Verify, added by hand: the
        acceptance (`accepted`: "the client", "SDS", or None for none), Release's failed line with
        `facts`, and the next round's Make, done, with `made_candidate`."""
        flow = self.flow
        round = flow.visits()[-1][1]
        if accepted == "the client":
            flow.accept(round)
        elif accepted == "SDS":
            flow.record.add(
                self.entry(AcceptedAsTheSameChange, Stage.RELEASE, round, matched_round=round - 1)
            )
        added = (
            self.entry(Moved, Stage.RELEASE, round),
            self.line(Stage.RELEASE, round, Outcome.FAILED, facts),
            self.entry(Moved, Stage.MAKE, round + 1),
            self.line(Stage.MAKE, round + 1, Outcome.DONE),
            self.entry(Made, Stage.MAKE, round + 1, candidate=made_candidate),
            self.entry(Moved, Stage.VERIFY, round + 1),
        )
        for entry in added:
            flow.record.add(entry)
        return flow

    def verified(self, made_candidate=None):
        """Verify's done line in round 1, from the conveyor."""
        self.to_verify(made_candidate)
        self.to_the_comparison()
        line = self.line_in(1)
        assert line is not None
        assert line.outcome is Outcome.DONE

    def past_the_files_read(self):
        """Run Verify's stage in this round, and when it calls the files read, take its reply, then
        the member's checks read's. Whether it called the files read: a candidate with no commit
        makes no call."""
        flow = self.flow
        assert flow.step().kind is StepKind.RAN
        if not self.files_calls_here():
            return False
        for kind in (StepKind.REPLIED, StepKind.RAN, StepKind.REPLIED):
            assert flow.step().kind is kind
        return True

    def to_the_comparison(self):
        """Step past the files read, and run Verify's stage on its reply."""
        if self.past_the_files_read():
            assert self.flow.step().kind is StepKind.RAN

    def files_calls_here(self):
        round = self.flow.visits()[-1][1]
        return [entry for entry in self.files_calls() if entry.round == round]

    def same_change_calls(self):
        """Each try of the same-change call, in order."""
        return self.calls_of(SAME_CHANGE)

    def through_the_comparison(self):
        """Reply to the same-change call's tries, running Verify's stage after each, until Verify
        has its line in this round."""
        flow = self.flow
        round = flow.visits()[-1][1]
        for _ in range(TRIES):
            if self.line_in(round) is not None:
                return
            assert flow.step().kind is StepKind.REPLIED
            assert flow.step().kind is StepKind.RAN
        assert self.line_in(round) is not None

    def line_in(self, round):
        return next((line for line in self.verify_lines() if line.round == round), None)

    def asked_rounds(self):
        return [same_change_call.asked(called.call.ask) for called in self.same_change_calls()]


@pytest.fixture
def rebuilding(flow):
    """Work a person at the client asked for."""
    return Rebuilding(flow, Door.SOMEONE_ASKED)


@pytest.fixture
def rebuilding_happened(flow):
    """Work that something happened to start."""
    return Rebuilding(flow, Door.SOMETHING_HAPPENED)
