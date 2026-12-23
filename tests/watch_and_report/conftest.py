"""Work that stands at Watch and report, built entry by entry, for Watch and report's tests.

`AtWatch` builds the record by hand: the work's first entry, a `Made` for each round whose
candidate it's given, Release's line in the last round, and, for an app Release deployed, Release's
running-commit read in that round. Given `before`, Release's health read before the merge, with
that answer, and the write that merged come before Release's line. `answer` runs the stage and adds
a reply to each call it gives back, as a station would, and the hold it gives back, as the conveyor
would, until it gives back a line, stuck, the hold again, or `steps` calls are answered. `takes`
does one such step for a call of a given name.

After a failed health read, `rollback_due` and the builders after it each stand one step further
along the rollback: the read of what the app runs, the deploy, the read after it, the hold, the
health read, the revert, its checks, the put, and the default branch holding the revert.
"""

import json
from dataclasses import dataclass, field

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import Deploys, DoesntDeploy
from sds.members_and_directives.people import Client, Member
from sds.modules.github import branch_delete_call, member_checks_call, put_call, revert_call
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import revert_branch, round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.member_checks_call import MemberChecks
from sds.modules.github.revert_answers import Revert, RevertAnswer
from sds.modules.github.revert_writer import Rollback
from sds.modules.github.write_answers import Put, PutAnswer
from sds.modules.github.write_answers import Why as PutWhy
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import (
    Called,
    Entry,
    Held,
    Made,
    Outcome,
    Replied,
    Requested,
    StageLine,
)
from sds.orchestrator.stage_contract import Given, Hold, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import work_name
from sds.watch_and_report.app_back import (
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
)
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from sds.watch_and_report.stage import WatchAndReportStage
from tests.orchestrator.conftest import START

WORK = "work-1"
OTHER_WORK = "work-2"
MEMBER = "member-1"
BASE = "1" * 40
COMMIT = "2" * 40
EARLIER_BASE = "3" * 40
EARLIER_COMMIT = "4" * 40
HEAD = "5" * 40
OTHER = "6" * 40
REVERT_COMMIT = "7" * 40
TREE = "8" * 40
HOST = "app-a.example.com"
PATH = "/version"
# Distinctive, so a test can show it never reaches a line or an error.
MARKER = "zz-watch-marker-q3"

CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE_ACTOR = Actor(ActorKind.MODULE, "module-1")
THE_MEMBER = Member(MEMBER, Client("client-1", "made-up identification"))

DEPLOYS = Deploys(
    member=THE_MEMBER,
    app="app-a-web",
    running_commit_host=HOST,
    running_commit_path=PATH,
    health_host=HOST,
    health_path="/health",
)
DOESNT_DEPLOY = DoesntDeploy(THE_MEMBER)

PASSED = HealthAnswer(Answer.PASSED)
FAILED = HealthAnswer(Answer.FAILED, reason=health.FAILED_READ)
COULDNT = HealthAnswer(Answer.COULDNT_CHECK, reason=health.COULDNT_READ)


def candidate(commit=COMMIT, base=BASE):
    return Candidate(commit=commit, base=base)


def branch(round, work=WORK):
    """The round's branch of `work`, whose first entry is at `START`."""
    return round_branch(work_name(work, START), round)


def the_reverts_branch(round=1, work=WORK):
    """The branch `work`'s rollback of `round` writes its revert on."""
    return revert_branch(work_name(work, START), round)


ROLLBACK = Rollback(WORK, COMMIT, BASE, the_reverts_branch())


def delete_reply(branch, commit, answer, head=None, by=MODULE_ACTOR, acted_on=None, deleted=None):
    """The module's reply to the delete of `branch` at `commit`: deleted acted on and deleted the
    branch, unless `acted_on` or `deleted` says otherwise; every other answer, nothing."""
    reason = "made-up" if answer is BranchDelete.COULDNT_CHECK else ""
    said = DeleteAnswer(asked_to_delete(branch, commit), answer, head=head, reason=reason)
    gone = (branch,) if answer is BranchDelete.DELETED else ()
    return Reply(
        by=by,
        data=branch_delete_call.reply(branch, commit, said),
        acted_on=gone if acted_on is None else acted_on,
        deleted=gone if deleted is None else deleted,
    )


def read_reply(commit, host=HOST, path=PATH, by=MODULE_ACTOR):
    """The running-commit module's reply: the commit the app reports, or couldn't check for
    None."""
    if commit is None:
        answer = RunningCommitAnswer(Report.COULDNT_CHECK, reason="made-up")
    else:
        answer = RunningCommitAnswer(Report.REPORTED, commit=commit)
    return Reply(by=by, data=running_commit.reply(host, path, answer))


def health_reply(answer=PASSED, host=HOST, path=DEPLOYS.health_path, by=MODULE_ACTOR, acted_on=()):
    """The health module's reply: `answer` for the read at `host` and `path`."""
    return Reply(by=by, data=health.reply(host, path, answer), acted_on=acted_on)


WRITTEN = RevertAnswer(revert_call.ASKED, Revert.DONE, REVERT_COMMIT, tree=TREE)
ALREADY_REVERTED = RevertAnswer(revert_call.ASKED, Revert.ALREADY_THERE, REVERT_COMMIT)
NOT_REVERTED = RevertAnswer(revert_call.ASKED, Revert.COULDNT_CHECK, reason="made-up")


CHECKS_PASSED = MemberChecks(Answer.PASSED, ("test",))
CHECKS_FAILED = MemberChecks(Answer.FAILED, ("test",), ("test",))
CHECKS_NOT_DONE = MemberChecks(Answer.COULDNT_CHECK, reason=member_checks_call.NOT_DONE)
NO_CHECKS = MemberChecks(Answer.COULDNT_CHECK, reason=member_checks_call.NO_CHECKS)
CHECKS_COULDNT = MemberChecks(Answer.COULDNT_CHECK, reason=member_checks_call.COULDNT_READ)

PUT_DONE = PutAnswer(put_call.ASKED, Put.DONE, REVERT_COMMIT)
PUT_MERGED = PutAnswer(put_call.ASKED, Put.MERGED, OTHER, tree=TREE, candidate_tree=TREE)
PUT_OTHER_FILES = PutAnswer(put_call.ASKED, Put.MERGED, OTHER, tree=HEAD, candidate_tree=TREE)
PUT_COULDNT = PutAnswer(put_call.ASKED, Put.COULDNT_CHECK, reason=put_call.COULDNT_PUT)

STARTED = DeployAnswer(Deploy.STARTED, resource=DEPLOYS.app, commit=BASE)
DEPLOY_REFUSED = DeployAnswer(Deploy.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
NOT_DEPLOYED = DeployAnswer(Deploy.COULDNT_CHECK, reason=deploy_call.COULDNT_DEPLOY)


def put_refused(why=PutWhy.BRANCH_MOVED, githubs_reason=None):
    """The default branch's move refused for `why`."""
    return PutAnswer(
        put_call.ASKED, Put.REFUSED, why=why, reason=why.value, githubs_reason=githubs_reason
    )


def checks_reply(answer=CHECKS_PASSED, commit=REVERT_COMMIT, by=MODULE_ACTOR, acted_on=()):
    """The GitHub module's read of the member's checks at `commit`, passed by default."""
    return Reply(by=by, data=member_checks_call.reply(commit, answer), acted_on=acted_on)


def put_reply(
    answer=PUT_DONE, candidate=REVERT_COMMIT, verified=COMMIT, by=MODULE_ACTOR, acted_on=None
):
    """The GitHub module's reply to the default branch's move to `candidate`: one that landed acted
    on the member, unless `acted_on` says otherwise; every other answer, nothing."""
    landed = answer.answer in (Put.DONE, Put.MERGED, Put.ALREADY_THERE)
    return Reply(
        by=by,
        data=put_call.reply(candidate, verified, answer),
        acted_on=((MEMBER,) if landed else ()) if acted_on is None else acted_on,
    )


def deploy_reply(answer=STARTED, app=DEPLOYS.app, commit=BASE, by=MODULE_ACTOR, acted_on=None):
    """The secret store module's reply to the deploy of `app` at `commit`: started acted on the
    member, unless `acted_on` says otherwise; every other answer, nothing."""
    started = answer.answer is Deploy.STARTED
    return Reply(
        by=by,
        data=deploy_call.reply(app, commit, answer),
        acted_on=((MEMBER,) if started else ()) if acted_on is None else acted_on,
    )


def refused(why, githubs_reason=None):
    """The rollback's refusal for `why`."""
    return RevertAnswer(
        revert_call.ASKED, Revert.REFUSED, why=why, reason=why.value, githubs_reason=githubs_reason
    )


def revert_reply(answer=WRITTEN, by=MODULE_ACTOR, acted_on=None, deleted=(), rollback=ROLLBACK):
    """The GitHub module's reply to `rollback`, of `COMMIT` to `BASE` by default: done and already
    there acted on the member, unless `acted_on` says otherwise; every other answer, nothing."""
    wrote = answer.answer in (Revert.DONE, Revert.ALREADY_THERE)
    return Reply(
        by=by,
        data=revert_call.reply(rollback, answer),
        acted_on=((MEMBER,) if wrote else ()) if acted_on is None else acted_on,
        deleted=deleted,
    )


@dataclass
class AtWatch:
    """A work's record at Watch and report in the last round. `made` holds each round's candidate,
    or None where Make made nothing. `released` is Release's line in the last round, or None, and
    `deployed` says whether Release's running-commit read is in that round. `part` is the release
    part given to the stage, `ended` whether the work's close or cancel counts, and `past_limit`
    whether the work is past the stage's time limit. `hold` is the round's hold, once it's kept."""

    made: list[Candidate | None] = field(default_factory=lambda: [candidate()])
    released: Outcome | None = Outcome.DONE
    deployed: bool = False
    part: Deploys | DoesntDeploy | None = None
    ended: bool = False
    past_limit: bool = False
    hold: Held | None = None
    before: HealthAnswer | None = None
    extra: list[Entry] = field(default_factory=list)
    replies: list[tuple[str, Reply, str | None, str]] = field(default_factory=list)

    @property
    def round(self):
        return len(self.made)

    def reply(self, name, reply, stood_in_for=None, ask="made-up"):
        self.replies.append((name, reply, stood_in_for, ask))
        return self

    def takes(self, name, reply):
        """The run gives back the call named `name`, and `reply` answers it."""
        call = called(self.run())
        assert call.name == name
        return self.reply(name, reply, ask=call.ask)

    def holds(self):
        """The run gives back the hold, and the record keeps it."""
        returned = self.run()
        assert returned.held is not None
        at = self._at(Stage.WATCH_AND_REPORT, self.round)
        self.hold = Held(**at, commit=returned.held.commit)
        return self

    def entries(self):
        kept: list[Entry] = [
            Requested(
                **self._at(Stage.INTAKE, 1, CLIENT),
                text="Show prices on the menu.",
                client="client-1",
                member=MEMBER,
            )
        ]
        for round, made in enumerate(self.made, start=1):
            if made is not None:
                kept.append(Made(**self._at(Stage.MAKE, round, MODULE_ACTOR), candidate=made))
        if self.deployed:
            read = ModuleCall(name="the read", ask="made-up", module=running_commit.MODULE)
            kept.append(Called(**self._at(Stage.RELEASE, self.round), call=read))
        if self.before is not None:
            kept += self._merged_after_a_health_read(self.before)
        if self.released is not None:
            line = StageLine(**self._at(Stage.RELEASE, self.round), outcome=self.released, line="-")
            kept.append(line)
        kept += self.extra
        for name, reply, stood_in_for, ask in self.replies:
            call = ModuleCall(name=name, ask=ask, module=GITHUB)
            at = self._at(Stage.WATCH_AND_REPORT, self.round)
            kept.append(Called(**at, call=call, stands_in_for=stood_in_for))
            kept.append(
                Replied(
                    **{**at, "by": reply.by}, call_name=name, reply=reply, stood_in_for=stood_in_for
                )
            )
        if self.hold is not None:
            kept.append(self.hold)
        return tuple(kept)

    def given(self):
        return Given(
            WORK,
            Stage.WATCH_AND_REPORT,
            self.round,
            self.entries(),
            release_part=self.part,
            ended=self.ended,
            past_limit=self.past_limit,
        )

    def run(self) -> Returned:
        return WatchAndReportStage().run(self.given())

    def raised(self, kind):
        with pytest.raises(kind) as raised:
            self.run()
        assert type(raised.value) is kind
        return raised.value

    def answer(self, station, steps=16):
        """Run the stage, adding `station`'s reply to each call it gives back, and the hold the
        first time it gives it back, until it gives back anything else, or after `steps` runs. Gives
        back the calls and what the last run gave back."""
        calls = []
        for _ in range(steps):
            returned = self.run()
            if returned.outcome is Outcome.HELD and self.hold is None:
                self.holds()
                continue
            if returned.outcome is not Outcome.CALL:
                return calls, returned
            assert isinstance(returned.call, ModuleCall)
            calls.append(returned.call)
            self.reply(returned.call.name, station(returned.call), ask=returned.call.ask)
        return calls, self.run()

    def _merged_after_a_health_read(self, answer):
        """Release's health read before the merge, replied `answer`, then the write, replied
        done, in the last round."""
        at = self._at(Stage.RELEASE, self.round)
        replied_at = {**at, "by": MODULE_ACTOR}
        read = ModuleCall(
            name="the read before", ask=health.ask(HOST, DEPLOYS.health_path), module=health.MODULE
        )
        write = ModuleCall(
            name="the write", ask=put_call.ask(COMMIT, BASE), module=GITHUB, may_act_on=(MEMBER,)
        )
        done = PutAnswer("made-up", Put.DONE, COMMIT)
        return [
            Called(**at, call=read),
            Replied(**replied_at, call_name=read.name, reply=health_reply(answer)),
            Called(**at, call=write),
            Replied(
                **replied_at,
                call_name=write.name,
                reply=Reply(
                    by=MODULE_ACTOR, data=put_call.reply(COMMIT, BASE, done), acted_on=(MEMBER,)
                ),
            ),
        ]

    @staticmethod
    def _at(stage, round, by=INSTANCE):
        return {"work": WORK, "stage": stage, "round": round, "by": by, "at": START}


def health_due(before=None):
    """Work Release deployed, with `before` as its health read before the merge, whose delete is
    answered and whose running-commit read confirmed the merged commit, so the health read is
    next."""
    at = AtWatch(deployed=True, part=DEPLOYS, before=before)
    at.reply(
        asked_to_delete(branch(1), COMMIT), delete_reply(branch(1), COMMIT, BranchDelete.DELETED)
    )
    return at.reply(READ, read_reply(COMMIT))


def rollback_due():
    """Work whose health read after the release failed, and that passed its health read before the
    merge, so the read of what the app runs is next."""
    return health_due(PASSED).takes(HEALTH, health_reply(FAILED))


def deploy_due():
    """The app reports the merged commit, so the rollback's deploy is next."""
    return rollback_due().takes(RUNNING, read_reply(COMMIT))


def back_due():
    """The rollback's deploy started, so the running-commit read after it is next."""
    return deploy_due().takes(ROLLBACK_DEPLOY, deploy_reply())


def hold_due():
    """The app reports the commit before the merge, so the hold is next."""
    return back_due().takes(ROLLBACK_READ, read_reply(BASE))


def health_again_due():
    """The work is held, so the health read of the app that's back is next."""
    return hold_due().holds()


def revert_due():
    """The app that's back passed its health check, so the revert is next."""
    return health_again_due().takes(ROLLBACK_HEALTH, health_reply(PASSED))


def checks_due(answer=WRITTEN):
    """The revert answered `answer`, done by default, so its checks are next."""
    return revert_due().takes(REVERT, revert_reply(answer))


def put_due(answer=CHECKS_PASSED):
    """The revert's checks answered `answer`, passed by default, so the default branch's move is
    next."""
    return checks_due().takes(CHECKS, checks_reply(answer))


def followed():
    """The default branch holds the revert."""
    return put_due().takes(PUT, put_reply())


def station(
    deletes=None,
    reads=None,
    healths=None,
    reverts=None,
    checks=None,
    puts=None,
    deploys=None,
):
    """A station that answers each branch delete with `deletes`' answer for its branch, deleted by
    default, as `(answer, head)`; each running-commit read with the next commit in `reads`; each
    health read with the next answer in `healths`, passed once it's empty; and each call of the
    rollback's, told apart from a delete by its ask, with the next answer in its own list, once
    it's empty done, passed, or started: `reverts`, `checks`, `puts`, and `deploys`."""
    deletes = deletes or {}
    reads = list(reads or [])
    healths = list(healths or [])
    reverts = list(reverts or [])
    checks = list(checks or [])
    puts = list(puts or [])
    deploys = list(deploys or [])

    def answering(call):
        if call.module == SECRET_STORE:
            app, commit = deploy_call.asked(call.ask)
            return deploy_reply(deploys.pop(0) if deploys else STARTED, app, commit)
        if call.module == health.MODULE:
            return health_reply(healths.pop(0) if healths else PASSED)
        if call.module == running_commit.MODULE:
            return read_reply(reads.pop(0))
        assert call.module == GITHUB
        keys = set(json.loads(call.ask))
        if keys == revert_call.ASK_KEYS:
            asked = revert_call.asked(call.ask)
            return revert_reply(reverts.pop(0) if reverts else WRITTEN, rollback=asked)
        if keys == member_checks_call.ASK_KEYS:
            at = member_checks_call.asked(call.ask)
            return checks_reply(checks.pop(0) if checks else CHECKS_PASSED, at)
        if keys == put_call.ASK_KEYS:
            return put_reply(puts.pop(0) if puts else PUT_DONE, *put_call.asked(call.ask))
        asked_branch, asked_commit = branch_delete_call.asked(call.ask)
        answer, head = deletes.get(asked_branch, (BranchDelete.DELETED, None))
        return delete_reply(asked_branch, asked_commit, answer, head)

    return answering


def called(returned: Returned) -> ModuleCall:
    """The module call a run gave back."""
    assert returned.outcome is Outcome.CALL
    assert isinstance(returned.call, ModuleCall)
    return returned.call


def held(returned: Returned, read: str = ROLLBACK_READ) -> None:
    """A run gave back held, adding nothing but the hold: the commit before the merge, on the read
    named `read` that reported it."""
    assert returned.outcome is Outcome.HELD
    assert returned.held == Hold(read, BASE)
    assert (returned.call, returned.names, returned.facts, returned.stuck_on) == (
        None,
        (),
        (),
        None,
    )


def stuck(returned: Returned, line: str, on: str) -> None:
    """A run gave the work out as stuck on the reply named `on`, with `line` and nothing else."""
    assert (returned.outcome, returned.line, returned.stuck_on) == (Outcome.STUCK, line, on)
    assert (returned.call, returned.held) == (None, None)
