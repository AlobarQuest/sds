"""The GitHub module's station: what a module call to the GitHub module reaches (D-130, D-141; rules
11, 21, 23, 25, 30).

The wiring builds it as `GitHubStation(actor, outbound, repository, read_out, *, timeout)`: the
module's actor; the outbound guard; the member's `RepositoryToken`, which asks the landlord caller
for a token at each call; the landlord caller's `read_out`, for a round's write; and each request's
timeout. It keys it by `MODULE`.

Which of the module's ten calls a call is, its ask's keys say: each call's ask has its own set,
and the call's own reader then reads it strictly (rule 30). A call to another module, an ask of no
call's shape, and one its reader refuses are refused with `ValueError` before a token is asked for
or anything is sent, in words that don't repeat the ask; the station gives no reply, so the conveyor
raises it, and it's never read as passed. With no token, each call replies its couldn't check, and
nothing is sent to GitHub.

The reads act on nothing. A write acts only when its call names what it may act on: the put, the
rollback, and the round's write each need the member whose repository this is, and the branch delete
needs its branch named as what it may act on and delete; otherwise it's refused before anything is
sent (rule 25). Any other call that names something to delete is refused too, since it deletes
nothing. A write's reply names the member as acted on only when the write holds, done or already
there; the delete's names the branch as acted on and deleted only when it's deleted. Asking again is
safe (rule 21), since each writer checks before it writes: the put lands only while the default
branch is at the verified commit, and finds the candidate already there, or, for a default branch
that requires a pull request, its branch's pull request merged; the rollback writes its revert on a
branch of its own, only while the default branch's head is the merged commit, and finds its revert
already there; the delete deletes only at
SDS's commit, and finds the branch already gone; and a round written again is already there.

The put's branch is the round's (`round_branch`), or, for a put asked at Watch and report, the
rollback's (`revert_branch`), which is also the only branch a rollback may name. Each is named from
the work's name outside the record, which the conveyor gives as `Asked.work_name`, and the call's
round, so a put or a rollback asked without it is refused.
"""

from collections.abc import Callable, Mapping
from typing import Any, Final

from sds.checks.json_object import object_from
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Outbound, seconds
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github import (
    branch_delete_call,
    files_changed_call,
    head_call,
    locked_version_call,
    member_checks_call,
    put_call,
    revert_call,
    round_write_call,
    same_change_call,
    scripts_call,
)
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import GitHubBranchDeleter, asked_to_delete
from sds.modules.github.branch_writer import GitHubBranchWriter, revert_branch, round_branch
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.member_checks_call import MemberChecks
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository_token import NO_TOKEN, RepositoryToken
from sds.modules.github.revert_answers import Revert, RevertAnswer
from sds.modules.github.revert_writer import GitHubRevertWriter
from sds.modules.github.round_write import (
    HOLDS_FILES,
    ReadOutFiles,
    RoundWrite,
    RoundWriteAnswer,
    write_round_from_launch,
)
from sds.modules.github.same_change import NOT_READ, Compared, Round, SameChange, compare
from sds.modules.github.write_answers import Put, PutAnswer
from sds.modules.github.writer import GitHubWriter
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply
from sds.orchestrator.stages import Stage

NOT_ITS_ASK: Final = "the GitHub station takes no ask of this shape"
NOT_THE_MEMBER: Final = "a write's call doesn't name the member whose repository this is"
DELETES_NOTHING: Final = "only a branch delete's call names something to delete"
NO_WORK_NAME: Final = "a put or a rollback needs the work's name outside the record"
NOT_ITS_BRANCH: Final = "a rollback's call names a branch that isn't the work's own for its round"
NOT_NAMED: Final = "a branch delete's call doesn't name its branch to act on and delete"
REVERTED: Final = frozenset({Revert.DONE, Revert.ALREADY_THERE})


class GitHubStation:
    def __init__(
        self,
        actor: Actor,
        outbound: Outbound,
        repository: RepositoryToken,
        read_out: ReadOutFiles,
        *,
        timeout: float,
    ) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODULE:
            raise ValueError("the GitHub station replies as a module")
        if type(repository) is not RepositoryToken or not callable(read_out):
            raise ValueError("the GitHub station takes a repository's token and a read-out")
        self._actor = actor
        self._outbound = outbound
        self._repository = repository
        self._read_out = read_out
        self._timeout = seconds(timeout)
        self._asks: Mapping[frozenset[str], Callable[..., Reply]] = {
            frozenset(): self._head,
            head_call.ASK_KEYS: self._head,
            files_changed_call.ASK_KEYS: self._files,
            locked_version_call.ASK_KEYS: self._locked,
            same_change_call.ASK_KEYS: self._same_change,
            member_checks_call.ASK_KEYS: self._member_checks,
            scripts_call.ASK_KEYS: self._scripts,
            put_call.ASK_KEYS: self._put,
            revert_call.ASK_KEYS: self._revert,
            branch_delete_call.ASK_KEYS: self._delete,
            round_write_call.ASK_KEYS: self._round_write,
        }

    def call(self, asking: Asked, /) -> Reply:
        """Do the one read or write the call's ask names, and reply with its answer."""
        call = asking.call
        if not isinstance(call, ModuleCall) or call.module != MODULE:
            raise ValueError("the GitHub station takes only a call to the GitHub module")
        body = object_from(call.ask) if type(call.ask) is str else None
        answer = None if body is None else self._asks.get(frozenset(body))
        if answer is None:
            raise ValueError(NOT_ITS_ASK)
        if call.may_delete and answer != self._delete:
            raise ValueError(DELETES_NOTHING)
        if answer in (self._put, self._revert):
            if asking.work_name is None:
                raise ValueError(NO_WORK_NAME)
            reverts = answer == self._revert or asking.stage is Stage.WATCH_AND_REPORT
            named = revert_branch if reverts else round_branch
            return answer(call, named(asking.work_name, asking.round))
        return answer(call)

    def _head(self, call: ModuleCall) -> Reply:
        commit = head_call.asked_either(call.ask)
        reader = self._reader()
        read = _couldnt(head_call.ASKED) if reader is None else reader.default_branch_head()
        if commit is None:
            return self._reply(head_call.reply_no_commit(read))
        return self._reply(head_call.reply(commit, read))

    def _files(self, call: ModuleCall) -> Reply:
        base, commit = files_changed_call.asked(call.ask)
        reader = self._reader()
        if reader is None:
            read = _couldnt(files_changed_call.ASKED)
        else:
            read = reader.files_changed(base, commit)
        return self._reply(files_changed_call.reply(base, commit, read))

    def _locked(self, call: ModuleCall) -> Reply:
        name, base, commit = locked_version_call.asked(call.ask)
        reader = self._reader()
        if reader is None:
            at_base = _couldnt(locked_version_call.ASKED_AT_BASE)
            at_commit = _couldnt(locked_version_call.ASKED_AT_COMMIT)
        else:
            at_base = reader.locked_version(base, name)
            at_commit = reader.locked_version(commit, name)
        return self._reply(locked_version_call.reply(name, base, commit, at_base, at_commit))

    def _same_change(self, call: ModuleCall) -> Reply:
        rounds = same_change_call.asked(call.ask)
        reader = self._reader()
        if reader is None:
            compared = SameChange(Compared.COULDNT_CHECK, NO_TOKEN)
        else:
            compared = _compared(reader, rounds)
        return self._reply(same_change_call.reply(rounds, compared))

    def _member_checks(self, call: ModuleCall) -> Reply:
        commit = member_checks_call.asked(call.ask)
        reader = self._reader()
        if reader is None:
            checks = MemberChecks(Answer.COULDNT_CHECK, reason=NO_TOKEN)
        else:
            checks = member_checks_call.read(reader, commit)
        return self._reply(member_checks_call.reply(commit, checks))

    def _scripts(self, call: ModuleCall) -> Reply:
        base, commit = scripts_call.asked(call.ask)
        reader = self._reader()
        if reader is None:
            differ = _couldnt(scripts_call.ASKED)
        else:
            differ = scripts_call.read(reader, base, commit)
        return self._reply(scripts_call.reply(base, commit, differ))

    def _put(self, call: ModuleCall, head: str) -> Reply:
        """The put, with `head` the branch that holds the candidate, which a pull request is
        from."""
        candidate, verified = put_call.asked(call.ask)
        self._check_names_the_member(call)
        token = self._repository.token()
        if token is None:
            answer = PutAnswer(put_call.ASKED, Put.COULDNT_CHECK, reason=NO_TOKEN)
        else:
            writer = self._built(GitHubWriter, token)
            answer = writer.put_on_default_branch(candidate, verified, head)
        acted = answer.answer in put_call.HOLDS_A_COMMIT
        return self._reply(put_call.reply(candidate, verified, answer), acted)

    def _revert(self, call: ModuleCall, branch: str) -> Reply:
        """The rollback, on `branch`, the work's own for it."""
        rollback = revert_call.asked(call.ask)
        if rollback.branch != branch:
            raise ValueError(NOT_ITS_BRANCH)
        self._check_names_the_member(call)
        token = self._repository.token()
        if token is None:
            answer = RevertAnswer(revert_call.ASKED, Revert.COULDNT_CHECK, reason=NO_TOKEN)
        else:
            writer = self._built(GitHubRevertWriter, token)
            answer = writer.roll_back(rollback)
        acted = answer.answer in REVERTED
        return self._reply(revert_call.reply(rollback, answer), acted)

    def _delete(self, call: ModuleCall) -> Reply:
        branch, commit = branch_delete_call.asked(call.ask)
        if branch not in call.may_act_on or branch not in call.may_delete:
            raise ValueError(NOT_NAMED)
        token = self._repository.token()
        if token is None:
            asked = asked_to_delete(branch, commit)
            answer = DeleteAnswer(asked, BranchDelete.COULDNT_CHECK, reason=NO_TOKEN)
        else:
            answer = self._built(GitHubBranchDeleter, token).delete_branch(branch, commit)
        gone = (branch,) if answer.answer is BranchDelete.DELETED else ()
        data = branch_delete_call.reply(branch, commit, answer)
        return Reply(by=self._actor, data=data, acted_on=gone, deleted=gone)

    def _round_write(self, call: ModuleCall) -> Reply:
        asked = round_write_call.asked(call.ask)
        self._check_names_the_member(call)
        token = self._repository.token()
        if token is None:
            answer = RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason=NO_TOKEN)
        else:
            writer = self._built(GitHubBranchWriter, token)
            answer = write_round_from_launch(asked, self._read_out, writer)
        acted = answer.answer in HOLDS_FILES
        return self._reply(round_write_call.reply(asked, answer), acted)

    def _reader(self) -> GitHubReader | None:
        token = self._repository.token()
        return None if token is None else self._built(GitHubReader, token)

    def _built[C](self, kind: Callable[..., C], token: SecretValue) -> C:
        """A reader or writer of `kind` for the repository, holding the call's token."""
        return kind(self._repository.repository, token, self._outbound, timeout=self._timeout)

    def _check_names_the_member(self, call: ModuleCall) -> None:
        if self._repository.member not in call.may_act_on:
            raise ValueError(NOT_THE_MEMBER)

    def _reply(self, data: str, acted: bool = False) -> Reply:
        acted_on = (self._repository.member,) if acted else ()
        return Reply(by=self._actor, data=data, acted_on=acted_on)


def _couldnt(asked: str) -> GitHubAnswer[Any]:
    return GitHubAnswer(asked, Read.COULDNT_CHECK, reason=NO_TOKEN)


def _compared(reader: GitHubReader, rounds: same_change_call.Rounds) -> SameChange:
    """Both rounds' line-by-line changes, then, when both are read, each round's modes at its commit
    for every file either changed, compared."""
    lines = (
        reader.lines_changed(rounds.accepted_base, rounds.accepted_commit),
        reader.lines_changed(rounds.rebuilt_base, rounds.rebuilt_commit),
    )
    if any(read.answer is not Read.THE_ANSWER for read in lines):
        return SameChange(Compared.COULDNT_CHECK, NOT_READ)
    paths = {change.path for read in lines for change in read.value or ()}
    accepted = Round(lines[0], reader.file_modes(rounds.accepted_commit, paths))
    rebuilt = Round(lines[1], reader.file_modes(rounds.rebuilt_commit, paths))
    return compare(accepted, rebuilt)
