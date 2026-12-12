"""Work that stands at Watch and report, built entry by entry, for Watch and report's tests.

`AtWatch` builds the record by hand: the work's first entry, a `Made` for each round whose
candidate it's given, Release's line in the last round, and, for an app Release deployed, Release's
running-commit read in that round. `answer` runs the stage and adds a reply to each call it gives
back, as a station would, until it gives back a line or `steps` calls are answered.
"""

from dataclasses import dataclass, field

import pytest

from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import Deploys, DoesntDeploy
from sds.members_and_directives.people import Client, Member
from sds.modules.github import branch_delete_call
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Entry, Made, Outcome, Replied, Requested, StageLine
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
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


def candidate(commit=COMMIT, base=BASE):
    return Candidate(commit=commit, base=base)


def branch(round, work=WORK):
    return round_branch(work, round)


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

    @staticmethod
    def _at(stage, round, by=INSTANCE):
        return {"work": WORK, "stage": stage, "round": round, "by": by, "at": START}


def station(deletes=None, reads=None):
    """A station that answers each branch delete with `deletes`' answer for its branch, deleted by
    default, as `(answer, head)`; and each running-commit read with the next commit in `reads`."""
    deletes = deletes or {}
    reads = list(reads or [])

    def answering(call):
        if call.module == GITHUB:
            asked_branch, asked_commit = branch_delete_call.asked(call.ask)
            answer, head = deletes.get(asked_branch, (BranchDelete.DELETED, None))
            return delete_reply(asked_branch, asked_commit, answer, head)
        assert call.module == running_commit.MODULE
        return read_reply(reads.pop(0))

    return answering


def called(returned: Returned) -> ModuleCall:
    """The module call a run gave back."""
    assert returned.outcome is Outcome.CALL
    assert isinstance(returned.call, ModuleCall)
    return returned.call
