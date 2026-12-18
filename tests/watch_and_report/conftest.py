"""Work that stands at Watch and report, built entry by entry, for Watch and report's tests.

`AtWatch` builds the record by hand: the work's first entry, a `Made` for each round whose
candidate it's given, Release's line in the last round, and, for an app Release deployed, Release's
running-commit read in that round. Given `before`, Release's health read before the merge, with
that answer, and the write that merged come before Release's line. `answer` runs the stage and adds
a reply to each call it gives back, as a station would, until it gives back a line or `steps` calls
are answered.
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
from sds.modules.github import branch_delete_call, head_call, put_call, revert_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.revert_answers import Revert, RevertAnswer
from sds.modules.github.revert_writer import Rollback
from sds.modules.github.write_answers import Put, PutAnswer
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Entry, Made, Outcome, Replied, Requested, StageLine
from sds.orchestrator.stage_contract import Given, Hold, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import work_name
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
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


HEAD_IS_THE_REVERT = GitHubAnswer(head_call.ASKED, Read.THE_ANSWER, REVERT_COMMIT)
HEAD_MOVED = GitHubAnswer(head_call.ASKED, Read.THE_ANSWER, HEAD)
HEAD_COULDNT = GitHubAnswer(head_call.ASKED, Read.COULDNT_CHECK, reason=head_call.COULDNT_READ)

STARTED = DeployAnswer(Deploy.STARTED, resource=DEPLOYS.app, commit=REVERT_COMMIT)
DEPLOY_REFUSED = DeployAnswer(Deploy.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
NOT_DEPLOYED = DeployAnswer(Deploy.COULDNT_CHECK, reason=deploy_call.COULDNT_DEPLOY)


def head_reply(answer=HEAD_IS_THE_REVERT, asked=REVERT_COMMIT, by=MODULE_ACTOR, acted_on=()):
    """The GitHub module's head read about `asked`: the revert commit by default."""
    return Reply(by=by, data=head_call.reply(asked, answer), acted_on=acted_on)


def deploy_reply(
    answer=STARTED, app=DEPLOYS.app, commit=REVERT_COMMIT, by=MODULE_ACTOR, acted_on=None
):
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


def revert_reply(answer=WRITTEN, by=MODULE_ACTOR, acted_on=None, deleted=()):
    """The GitHub module's reply to the rollback of `COMMIT` to `BASE`: done and already there
    acted on the member, unless `acted_on` says otherwise; every other answer, nothing."""
    wrote = answer.answer in (Revert.DONE, Revert.ALREADY_THERE)
    return Reply(
        by=by,
        data=revert_call.reply(Rollback(WORK, COMMIT, BASE), answer),
        acted_on=((MEMBER,) if wrote else ()) if acted_on is None else acted_on,
        deleted=deleted,
    )


@dataclass
class AtWatch:
    """A work's record at Watch and report in the last round. `made` holds each round's candidate,
    or None where Make made nothing. `released` is Release's line in the last round, or None, and
    `deployed` says whether Release's running-commit read is in that round. `part` is the release
    part given to the stage, and `ended` whether the work's close or cancel counts."""

    made: list[Candidate | None] = field(default_factory=lambda: [candidate()])
    released: Outcome | None = Outcome.DONE
    deployed: bool = False
    part: Deploys | DoesntDeploy | None = None
    ended: bool = False
    before: HealthAnswer | None = None
    extra: list[Entry] = field(default_factory=list)
    replies: list[tuple[str, Reply, str | None]] = field(default_factory=list)

    @property
    def round(self):
        return len(self.made)

    def reply(self, name, reply, stood_in_for=None):
        self.replies.append((name, reply, stood_in_for))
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
        for name, reply, stood_in_for in self.replies:
            call = ModuleCall(name=name, ask="made-up", module=GITHUB)
            at = self._at(Stage.WATCH_AND_REPORT, self.round)
            kept.append(Called(**at, call=call, stands_in_for=stood_in_for))
            kept.append(
                Replied(
                    **{**at, "by": reply.by}, call_name=name, reply=reply, stood_in_for=stood_in_for
                )
            )
        return tuple(kept)

    def given(self):
        return Given(
            WORK,
            Stage.WATCH_AND_REPORT,
            self.round,
            self.entries(),
            release_part=self.part,
            ended=self.ended,
        )

    def run(self) -> Returned:
        return WatchAndReportStage().run(self.given())

    def raised(self, kind):
        with pytest.raises(kind) as raised:
            self.run()
        assert type(raised.value) is kind
        return raised.value

    def answer(self, station, steps=12):
        """Run the stage, adding `station`'s reply to each call it gives back, until it gives back
        anything but a call, or `steps` calls are answered. Gives back the calls and what the last
        run gave back."""
        calls = []
        for _ in range(steps):
            returned = self.run()
            if returned.outcome is not Outcome.CALL:
                return calls, returned
            assert isinstance(returned.call, ModuleCall)
            calls.append(returned.call)
            self.reply(returned.call.name, station(returned.call))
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


def revert_due():
    """Work whose health read after the release failed, and that passed its health read before the
    merge, so the rollback is next."""
    return health_due(PASSED).reply(HEALTH, health_reply(FAILED))


def deploy_due(answer=WRITTEN):
    """Work whose rollback answered `answer`, done by default, and whose head read gave the revert
    commit, so the revert's deploy is next."""
    return revert_due().reply(REVERT, revert_reply(answer)).reply(REVERT_HEAD, head_reply())


def revert_read_due():
    """Work whose revert's deploy started, so the running-commit read of the revert is next."""
    return deploy_due().reply(REVERT_DEPLOY, deploy_reply())


def station(deletes=None, reads=None, healths=None, reverts=None, heads=None, deploys=None):
    """A station that answers each branch delete with `deletes`' answer for its branch, deleted by
    default, as `(answer, head)`; each running-commit read with the next commit in `reads`; each
    health read with the next answer in `healths`, passed once it's empty; each rollback, told
    apart from a delete by its ask, with the next answer in `reverts`, done once it's empty; each
    head read with the next answer in `heads`, the revert commit once it's empty; and each deploy
    with the next answer in `deploys`, started once it's empty."""
    deletes = deletes or {}
    reads = list(reads or [])
    healths = list(healths or [])
    reverts = list(reverts or [])
    heads = list(heads or [])
    deploys = list(deploys or [])

    def answering(call):
        if call.module == GITHUB and set(json.loads(call.ask)) == revert_call.ASK_KEYS:
            return revert_reply(reverts.pop(0) if reverts else WRITTEN)
        if call.module == GITHUB and set(json.loads(call.ask)) == head_call.ASK_KEYS:
            asked = head_call.asked(call.ask)
            return head_reply(heads.pop(0) if heads else HEAD_IS_THE_REVERT, asked)
        if call.module == SECRET_STORE:
            app, commit = deploy_call.asked(call.ask)
            return deploy_reply(deploys.pop(0) if deploys else STARTED, app, commit)
        if call.module == GITHUB:
            asked_branch, asked_commit = branch_delete_call.asked(call.ask)
            answer, head = deletes.get(asked_branch, (BranchDelete.DELETED, None))
            return delete_reply(asked_branch, asked_commit, answer, head)
        if call.module == health.MODULE:
            return health_reply(healths.pop(0) if healths else PASSED)
        assert call.module == running_commit.MODULE
        return read_reply(reads.pop(0))

    return answering


def called(returned: Returned) -> ModuleCall:
    """The module call a run gave back."""
    assert returned.outcome is Outcome.CALL
    assert isinstance(returned.call, ModuleCall)
    return returned.call


def held(returned: Returned, read: str = REVERT_READ) -> None:
    """A run gave back held, adding nothing but the hold: the revert commit, on the revert's read
    named `read`."""
    assert returned.outcome is Outcome.HELD
    assert returned.held == Hold(read, REVERT_COMMIT)
    assert (returned.call, returned.names, returned.facts, returned.stuck_on) == (
        None,
        (),
        (),
        None,
    )
