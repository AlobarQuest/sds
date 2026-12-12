"""Watch and report on the conveyor: the flow with Watch and report's own stage joined, a footprint
reader, and the GitHub and running-commit modules' stations.

The scripted stages up to Release stand in for theirs. `Watching` adds a round's `Made` by hand as
the work reaches Make, since the scripted Make keeps none. For an app Release deployed, the scripted
Release calls the running-commit module once, then gives its done line, as Release's own path does
(`sds.release.deploy`). The GitHub station answers each branch delete with `deletes`' answer for
its branch, deleted by default. The running-commit station answers Release's read with the merged
commit, and each of Watch and report's reads with the next commit in `reads`, couldn't check for
None, and no reply once `reads` is empty. The health station answers each of Watch and report's
health reads with the next answer in `healths`, no reply for None, and passed once it's empty.
With `merges_after_a_health_read`, the scripted Release first asks the health read before the merge,
which takes its answer from `healths` too, and the write, which the GitHub station answers done; the
GitHub station answers each rollback, told apart from a delete by its ask, with the next answer in
`reverts`, no reply for None, and done once it's empty, and each head read, told apart by its ask
too, with the next answer in `heads`, no reply for None, and the revert commit once it's empty.
The secret store station answers each deploy with the next answer in `deploys`, no reply for None,
and started once it's empty. The revert's running-commit read takes its commit from `reads`.
"""

import json
from collections.abc import Callable
from datetime import timedelta

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.candidate import Candidate
from sds.modules.github import branch_delete_call, head_call, put_call, revert_call
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.write_answers import Put, PutAnswer
from sds.modules.health import call as health
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Made, Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import WHY_THE_WORK_ENDS, Door, WhyTheWorkEnds
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from tests.orchestrator.conftest import GOING_ON, ScriptedStation
from tests.orchestrator.release_part.conftest import Reader, ReadingFlow
from tests.release.after_the_merge.conftest import THE_MEMBER, deploys, doesnt_deploy, gives
from tests.release.conftest import MEMBER, first_entry
from tests.watch_and_report.conftest import (
    BASE,
    HEAD_IS_THE_REVERT,
    HOST,
    PASSED,
    PATH,
    STARTED,
    WRITTEN,
    delete_reply,
    deploy_reply,
    head_reply,
    health_reply,
    read_reply,
    revert_reply,
)

COMMIT = "2" * 40
EARLIER_COMMIT = "4" * 40
OTHER = "6" * 40
WAIT = 600
# Release's own running-commit read, as the scripted Release asks it.
RELEASES_READ = ModuleCall(
    name="the commit the member's app reports it runs",
    ask=running_commit.ask(HOST, PATH),
    module=running_commit.MODULE,
)
# Release's health read before the merge, and its write, as the scripted Release asks them.
HEALTH_BEFORE = ModuleCall(
    name="the health read before the merge",
    ask=health.ask(HOST, "/health"),
    module=health.MODULE,
)
WRITE = ModuleCall(
    name="the write", ask=put_call.ask(COMMIT, BASE), module=GITHUB, may_act_on=(MEMBER,)
)
OUT_OF_DATE = WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE)


class Watching:
    """Work someone asked for, on the conveyor, with Watch and report's own stage joined.
    `commits` is the commit each round's `Made` holds; a round it doesn't name makes nothing.
    `statement` is the statement each `Made` holds, none by default."""

    def __init__(self, deployed=False, commits=None, wait=0):
        flow = ReadingFlow()
        self.flow = flow
        flow.join_watch_and_report()
        flow.wait = wait
        flow.record.add(first_entry(Door.SOMEONE_ASKED))
        self.reader = Reader(gives(THE_MEMBER, deploys() if deployed else doesnt_deploy()))
        flow.release_parts = self.reader
        self.commits = {1: COMMIT} if commits is None else commits
        self.statement: tuple[tuple[ItemKind, str], ...] = ()
        self.deletes = {}
        self.reads = []
        self.healths = []
        self.reverts = []
        self.heads = []
        self.deploys = []
        self.at_verify: Callable[[], None] = flow.accept
        self.github = ScriptedStation(flow.module_actor)
        self.github.script = self._delete
        self.running = ScriptedStation(flow.module_actor)
        self.running.script = self._read
        flow.modules[GITHUB] = self.github
        flow.modules[running_commit.MODULE] = self.running
        self.healthy = ScriptedStation(flow.module_actor)
        self.healthy.script = self._health
        flow.modules[health.MODULE] = self.healthy
        self.landlord = ScriptedStation(flow.module_actor)
        self.landlord.script = self._deploy
        flow.modules[SECRET_STORE] = self.landlord
        if deployed:
            flow.stages[Stage.RELEASE].calls_then_done(RELEASES_READ)

    def merges_after_a_health_read(self):
        """The scripted Release asks the health read before the merge, the write, and its
        running-commit read, in turn, each once it has the one before's reply, then is done."""
        calls = (HEALTH_BEFORE, WRITE, RELEASES_READ)

        def script(given):
            replied = {entry.key.name for entry in given.replies()}
            call = next((each for each in calls if each.name not in replied), None)
            if call is None:
                return Returned(Outcome.DONE, "done after the calls")
            return Returned(Outcome.CALL, "a station is called", call=call)

        self.flow.stages[Stage.RELEASE].script = script
        return self

    def reverts_asked(self):
        return [entry for entry in self.calls() if _is_a_rollback(entry.call)]

    def asked_of(self, module):
        return [
            entry
            for entry in self.calls()
            if isinstance(entry.call, ModuleCall) and entry.call.module == module
        ]

    def run(self):
        """Step, accepting what waits at Verify, and adding a round's `Made` as the work reaches
        Make, until the work stops moving. Gives back the last step."""
        flow = self.flow
        for _ in range(200):
            self._made_here()
            step = flow.step()
            if step.kind is StepKind.WAITING and flow.visits()[-1][0] is Stage.VERIFY:
                self.at_verify()
            elif step.kind not in GOING_ON:
                return step
        raise AssertionError("the work never stopped moving")

    def run_to_watch_and_report(self):
        """Step until the work stands at Watch and report, before its stage runs."""
        return self.run_to(Stage.WATCH_AND_REPORT)

    def run_to(self, stage):
        """Step until the work stands at `stage`, before its stage runs, adding a round's `Made` as
        the work reaches Make. Gives back the flow."""
        flow = self.flow
        for _ in range(200):
            self._made_here()
            if flow.visits() and flow.visits()[-1][0] is stage:
                return flow
            if flow.step().kind is StepKind.WAITING:
                flow.accept()
        raise AssertionError(f"the work never reached {stage.value}")

    def lines(self):
        return [line for line in self.flow.of(StageLine) if line.stage is Stage.WATCH_AND_REPORT]

    def calls(self):
        return [entry for entry in self.flow.of(Called) if entry.stage is Stage.WATCH_AND_REPORT]

    def reads_asked(self):
        return [
            entry
            for entry in self.calls()
            if isinstance(entry.call, ModuleCall) and entry.call.module == running_commit.MODULE
        ]

    def healths_asked(self):
        return [
            entry
            for entry in self.calls()
            if isinstance(entry.call, ModuleCall) and entry.call.module == health.MODULE
        ]

    def arrival(self):
        [arrived] = [
            entry for entry in self.flow.of(Moved) if entry.stage is Stage.WATCH_AND_REPORT
        ]
        return arrived.at

    def _made_here(self):
        flow = self.flow
        if not flow.visits() or flow.visits()[-1][0] is not Stage.MAKE:
            return
        round = flow.visits()[-1][1]
        commit = self.commits.get(round)
        if commit is None or any(made.round == round for made in flow.of(Made)):
            return
        flow.record.add(
            Made(
                work=flow.work,
                stage=Stage.MAKE,
                round=round,
                by=flow.module_actor,
                at=flow.now,
                candidate=Candidate(commit=commit, base=BASE, statement=self.statement),
            )
        )

    def _delete(self, placed):
        if _is_a_rollback(placed.call):
            return self._revert()
        if set(json.loads(placed.call.ask)) == head_call.ASK_KEYS:
            answer = self.heads.pop(0) if self.heads else HEAD_IS_THE_REVERT
            if answer is None:
                return None
            return head_reply(answer, head_call.asked(placed.call.ask), by=self.flow.module_actor)
        if placed.call.name == WRITE.name:
            done = PutAnswer("made-up", Put.DONE, COMMIT)
            data = put_call.reply(COMMIT, BASE, done)
            return Reply(by=self.flow.module_actor, data=data, acted_on=(MEMBER,))
        branch, commit = branch_delete_call.asked(placed.call.ask)
        answer, head = self.deletes.get(branch, (BranchDelete.DELETED, None))
        return delete_reply(branch, commit, answer, head)

    def _read(self, placed):
        if placed.stage is Stage.RELEASE:
            return read_reply(COMMIT)
        if not self.reads:
            return None
        return read_reply(self.reads.pop(0))

    def _revert(self):
        if not self.reverts:
            return revert_reply(WRITTEN, by=self.flow.module_actor)
        answer = self.reverts.pop(0)
        return None if answer is None else revert_reply(answer, by=self.flow.module_actor)

    def _deploy(self, placed):
        app, commit = deploy_call.asked(placed.call.ask)
        answer = self.deploys.pop(0) if self.deploys else STARTED
        if answer is None:
            return None
        return deploy_reply(answer, app, commit, by=self.flow.module_actor)

    def _health(self, placed):
        if not self.healths:
            return health_reply(PASSED)
        answer = self.healths.pop(0)
        return None if answer is None else health_reply(answer)


def _is_a_rollback(call):
    return (
        isinstance(call, ModuleCall)
        and call.module == GITHUB
        and set(json.loads(call.ask)) == revert_call.ASK_KEYS
    )


def ends_out_of_date(flow):
    """Verify fails, saying the proposal is out of date (D-124)."""
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.FAILED, "the proposal is out of date", facts=(OUT_OF_DATE,)
    )


def later(flow, seconds):
    """`seconds` after now."""
    return flow.now + timedelta(seconds=seconds)
