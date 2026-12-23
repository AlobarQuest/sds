"""The rollback after a failed health read, for an app that wasn't failing before the merge (D-154),
or one SDS can't say was, after the Warden's retry (D-157 A): the app goes back first, and the
default branch follows.

`health_after.FailedHealth.rolls_back` is the one home of when it's asked. The merged commit is the
one Release's write put on the default branch (`read_again.merged_commit_of`), and the commit before
the merge is the candidate's base (`read_again.merged_candidate`). First `app_back` puts the app
back on the commit before the merge, which ends in the hold. Then, with the hold in the record, the
branch follows, one call a run, each asked until this round holds its reply:

1. The revert, to the GitHub module's revert writer, never a model: one commit on the merged commit,
   whose files are those of the commit before the merge, on a branch of its own that the work names
   (`branch_writer.revert_branch`). It's written only while the default branch's head is the merged
   commit.
2. The member's checks on the revert commit, the read Verify asks of a candidate. Passed goes on,
   and so does a default branch that requires no check. A check not yet completed gives a new
   numbered read, until the stage's time limit.
3. The put, the write Release asks: the default branch moves to the revert commit only while it's at
   the merged commit, through a pull request where one is required. A merge whose files aren't the
   revert's doesn't count (rule 27).

Then the stage gives back the hold again, which adds nothing, and the work waits held until the
Warden lifts it (rule 36). A refusal at any step, a check that failed, and a check that doesn't
finish within the time limit each give the work out as stuck on the reply that holds why, with a
line that holds none of GitHub's words; so does a call that couldn't check in any of its
`this_round.TRIES` tries. The app keeps running the commit before the merge meanwhile.

After the Warden's retry of stuck work, the calls of the step the stuck entry names, and every call
after it, are asked again under new names (`this_round.chain_after_retries`); the steps before it
keep their kept replies (D-158). A retry before the hold starts again from what the app reports it's
running (D-162). The health read that failed keeps its name, so the failed check stands.

`stands` tells, from the record alone, how far the rollback got: the one home of that reading, for
the account of a close or a cancel (`sds.orchestrator.stage_account`), and for whether the branch
still catches up (`catching_up`). `not_back` tells, from the reply stuck work names, what SDS knows
the app runs while it isn't back, for the alert that raises the work (`sds.instance.alarm`, D-162).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy
from sds.members_and_directives.footprint import Deploys
from sds.modules.github import member_checks_call, put_call, revert_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_writer import revert_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.member_checks_call import MemberChecks
from sds.modules.github.revert_answers import Revert, RevertAnswer
from sds.modules.github.revert_writer import Rollback as RevertAsked
from sds.modules.github.write_answers import Put, PutAnswer
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.entries import Called, Outcome, Replied
from sds.orchestrator.place import first_entry
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import (
    TRIES,
    by_the_module,
    chain_after_retries,
    numbered,
    tries,
    try_of,
)
from sds.watch_and_report.app_back import (
    MAY_STILL_RUN,
    REPORTS_ANOTHER,
    ROLLBACK_DEPLOY,
    ROLLBACK_HEALTH,
    ROLLBACK_READ,
    RUNNING,
    STILL_RUNNING,
    BackNames,
    Rollback,
    app_back,
)
from sds.watch_and_report.calls import Answered, Ask, CouldntCheckError, ReadReply, answered
from sds.watch_and_report.read_again import merged_candidate, merged_commit_of

# Each call's name is what it asks.
REVERT: Final = "the merged commit's revert, written on its own branch"
CHECKS: Final = "the member's own checks on the revert commit"
PUT: Final = "the revert commit put on the default branch"

FOLLOWED_LINE: Final = "the default branch holds the revert, and the change stays held"
APP_IS_BACK: Final = (
    "the app runs the commit before the merge: the work is stuck at Watch and report"
)
REVERT_REFUSED_LINE: Final = f"the revert was refused, so nothing was written, and {APP_IS_BACK}"
CHECK_FAILED_LINE: Final = (
    f"a check the default branch requires failed on the revert, so the branch wasn't moved, and "
    f"{APP_IS_BACK}"
)
CHECKS_UNFINISHED_LINE: Final = (
    "the checks the default branch requires didn't finish on the revert within the time limit, so "
    f"the branch wasn't moved, and {APP_IS_BACK}"
)
PUT_REFUSED_LINE: Final = (
    f"the default branch's move to the revert was refused, so the branch wasn't moved, and "
    f"{APP_IS_BACK}"
)
OTHER_FILES_LINE: Final = (
    f"the revert merged, and the merge's files aren't the revert's, and {APP_IS_BACK}"
)
UNCHECKED_LINE: Final = (
    f"SDS couldn't check whether the default branch followed the rollback, and {APP_IS_BACK}"
)

PUT_WHAT: Final = "the default branch's move to the revert"
WROTE: Final = frozenset({Revert.DONE, Revert.ALREADY_THERE})
# The checks read's couldn't check that a later read can still settle, and the one that says there's
# nothing to wait for.
SETTLES: Final = frozenset({member_checks_call.NOT_DONE, member_checks_call.NO_CHECKS})

# The rollback's chain of calls, a step to each retry. A retry of any call before the hold starts
# again from what the app reports it's running (D-162).
CHAIN: Final = (
    (RUNNING, ROLLBACK_DEPLOY, ROLLBACK_READ),
    (ROLLBACK_HEALTH,),
    (REVERT,),
    (CHECKS,),
    (PUT,),
)
CALLS: Final = tuple(name for step in CHAIN for name in step)


def reverted(given: Given, part: Deploys) -> Returned:
    """The rollback's next call, the hold, or stuck."""
    *back, revert, checks, put = chain_after_retries(given, CHAIN)
    merged, before, member = merged_commit_of(given), _before(given), _member(given)
    hold = app_back(given, part, Rollback(member, merged, before), BackNames(*back))
    if isinstance(hold, Returned):
        return hold
    commit = _written(given, revert, member)
    if isinstance(commit, Returned):
        return commit
    waits = _checked(given, checks, commit) or _put(given, put, commit, merged, member)
    return waits or Returned(Outcome.HELD, FOLLOWED_LINE, held=hold)


def is_the_rollbacks(name: str) -> bool:
    """Whether `name` is a call of the rollback's, under any retry, read, or try."""
    return any(try_of(name, call) is not None for call in CALLS)


def is_the_rollbacks_deploy(name: str) -> bool:
    """Whether `name` is the rollback's deploy of the app, under any retry or try."""
    return try_of(name, ROLLBACK_DEPLOY) is not None


def writes_the_revert(name: str) -> bool:
    """Whether `name` is the revert's own call: it writes SDS's branch alone, which the work's end
    deletes once a reply names its commit."""
    return try_of(name, REVERT) is not None


@dataclass(frozen=True)
class Stands:
    """How far this round's rollback got, from the kept replies the modules themselves gave.

    `runs` is the commit the app reported before the rollback, or None when it isn't known.
    `deployed` is whether a deploy started, `revert` the revert commit written on its own branch,
    `followed` whether the default branch holds its files, and `other_files` whether it merged with
    files that aren't the revert's (rule 27). `deployed` and `followed` read every try, before and
    after the Warden's retries, and are None when none did it and one has no reply that says, so
    SDS never says a step wasn't done that may have been (build quality 2)."""

    runs: str | None
    deployed: bool | None
    revert: str | None
    followed: bool | None
    other_files: bool = False


def rollback_asked(given: Given) -> bool:
    """Whether this round's rollback has asked anything."""
    return given.asked(RUNNING)


def stands(given: Given) -> Stands:
    """How far this round's rollback got."""
    running, _, _, _, revert, _, _ = chain_after_retries(given, CHAIN)
    puts = _every(given, PUT, _put_reply)
    return Stands(
        runs=_kept(given, running, _reported),
        deployed=_any(_every(given, ROLLBACK_DEPLOY, _started)),
        revert=_kept(given, revert, _revert_commit),
        followed=_any([None if put is None else _landed(put) for put in puts]),
        other_files=any(
            put is not None and put.answer is Put.MERGED and not _landed(put) for put in puts
        ),
    )


def not_back(given: Given, stuck_on: str) -> str | None:
    """What SDS knows the app runs, in fixed words, for work stuck on the reply named `stuck_on`
    before the app was back (D-162); None when it's stuck on any other call. The landlord is asked
    to deploy only once the app reported the merged commit, so a refused deploy leaves it running.
    A read that reports no commit, or can't be read, is couldn't check (build quality 2)."""
    if try_of(stuck_on, ROLLBACK_DEPLOY) is not None:
        return STILL_RUNNING
    if try_of(stuck_on, RUNNING) is None and try_of(stuck_on, ROLLBACK_READ) is None:
        return None
    replied = next(
        (
            entry
            for entry in given.replies()
            if (entry.round, entry.call_name) == (given.round, stuck_on)
        ),
        None,
    )
    commit = None if replied is None else _read_back(given, replied, _reported)
    if commit is None:
        return MAY_STILL_RUN
    return STILL_RUNNING if commit == merged_commit_of(given) else REPORTS_ANOTHER


def _any(said: list[bool | None]) -> bool | None:
    """True when one says so; None when none does and one can't say; False otherwise."""
    if True in said:
        return True
    return None if None in said else False


def check_its_place(given: Given, stuck_on: str) -> None:
    """Raises `UnplacedStuckError` when `stuck_on` isn't a call of the rollback's."""
    if not is_the_rollbacks(stuck_on):
        raise UnplacedStuckError(given.work)


def _kept[T](given: Given, name: str, read: Callable[[str, str], T]) -> T | None:
    """What `read` gives for the ask and the reply of the call named `name`'s latest try. None when
    it has no reply, the module itself didn't give it (rule 16), or either can't be read (rule
    30)."""
    replied = tries(given, name).replied
    return None if replied is None else _read_back(given, replied, read)


def _every[T](given: Given, call: str, read: Callable[[str, str], T | None]) -> list[T | None]:
    """What `read` gives for each try of `call` asked in this round, under any of the Warden's
    retries, as `_kept` gives it."""
    replies = {entry.call_name: entry for entry in given.replies() if entry.round == given.round}
    asked = [
        entry.name
        for entry in given.entries
        if isinstance(entry, Called)
        and (entry.stage, entry.round) == (given.stage, given.round)
        and try_of(entry.name, call) is not None
    ]
    return [_read_back(given, replies[name], read) if name in replies else None for name in asked]


def _read_back[T](given: Given, replied: Replied, read: Callable[[str, str], T]) -> T | None:
    if not by_the_module(replied):
        return None
    ask = given.ask_of(replied.call_name)
    if ask is None:
        return None
    try:
        return read(ask, replied.reply.data)
    except (ValueError, CouldntCheck):
        # Not swallowed: an ask or a reply that can't be read says nothing, and None says so.
        return None


def _reported(ask: str, data: str) -> str | None:
    return running_commit.read_reply(data, *running_commit.asked(ask)).commit


def _started(ask: str, data: str) -> bool | None:
    answer = deploy_call.read_reply(data, *deploy_call.asked(ask)).answer
    return None if answer is Deploy.COULDNT_CHECK else answer is Deploy.STARTED


def _revert_commit(ask: str, data: str) -> str | None:
    return revert_call.read_reply(data, revert_call.asked(ask)).commit


def _put_reply(ask: str, data: str) -> PutAnswer | None:
    answer = put_call.read_reply(data, *put_call.asked(ask))
    return None if answer.answer is Put.COULDNT_CHECK else answer


def _landed(answer: PutAnswer) -> bool:
    """Whether the default branch holds the revert's files (rule 27)."""
    if answer.answer is Put.MERGED:
        return answer.tree == answer.candidate_tree
    return answer.answer in put_call.HOLDS_A_COMMIT


def _written(given: Given, name: str, member: str) -> Returned | str:
    """The revert commit on its own branch, once it's written."""
    asked = RevertAsked(
        given.work,
        merged_commit_of(given),
        _before(given),
        revert_branch(given.work_name(), given.round),
    )
    revert = answered(
        given,
        _on_github(
            name,
            revert_call.WHAT,
            revert_call.ask(asked),
            "the GitHub module is asked to write the merged commit's revert on its own branch",
            may_act_on=(member,),
        ),
        lambda data: _read_revert(given, data, asked, member),
    )
    if isinstance(revert, Returned):
        return revert
    if revert.answer.commit is None:
        return Returned(Outcome.STUCK, REVERT_REFUSED_LINE, stuck_on=revert.name)
    return revert.answer.commit


def _checked(given: Given, name: str, commit: str) -> Returned | None:
    """None once the checks the default branch requires passed on `commit`, or it requires none."""
    number = 1
    while True:
        read = _checks_read(given, numbered(name, number), commit)
        if isinstance(read, Returned):
            return read
        if read.answer.answer is Answer.FAILED:
            return Returned(Outcome.STUCK, CHECK_FAILED_LINE, stuck_on=read.name)
        if read.answer.reason != member_checks_call.NOT_DONE:
            return None
        if given.past_limit and not given.asked(numbered(name, number + 1)):
            return Returned(Outcome.STUCK, CHECKS_UNFINISHED_LINE, stuck_on=read.name)
        number += 1


def _checks_read(given: Given, name: str, commit: str) -> Returned | Answered[MemberChecks]:
    return answered(
        given,
        _on_github(
            name,
            member_checks_call.WHAT,
            member_checks_call.ask(commit),
            "the GitHub module is asked how the default branch's required checks stand on the "
            "revert commit",
        ),
        lambda data: _read_checks(given, data, commit),
    )


def _put(given: Given, name: str, commit: str, merged: str, member: str) -> Returned | None:
    """None once the default branch holds the revert `commit`."""
    put = answered(
        given,
        _on_github(
            name,
            PUT_WHAT,
            put_call.ask(commit, merged),
            "the GitHub module is asked to put the revert commit on the default branch",
            may_act_on=(member,),
        ),
        lambda data: _read_put(given, data, commit, merged, member),
    )
    if isinstance(put, Returned):
        return put
    if put.answer.answer is Put.REFUSED:
        return Returned(Outcome.STUCK, PUT_REFUSED_LINE, stuck_on=put.name)
    if not _landed(put.answer):
        return Returned(Outcome.STUCK, OTHER_FILES_LINE, stuck_on=put.name)
    return None


def _on_github(
    name: str, what: str, ask: str, line: str, *, may_act_on: tuple[str, ...] = ()
) -> Ask:
    return Ask(
        name=name,
        what=what,
        module=GITHUB,
        ask=ask,
        may_act_on=may_act_on,
        may_delete=(),
        line=line,
        tries_used=f"the GitHub module couldn't check {what} in any of its {TRIES} tries",
        stuck_line=UNCHECKED_LINE,
    )


def _before(given: Given) -> str:
    before = merged_candidate(given).base
    assert before is not None
    return before


def _member(given: Given) -> str:
    first = first_entry(given.work, given.entries)
    if first is None:
        raise NoMemberError(given.work)
    return first.member


def _read_revert(
    given: Given, data: object, asked: RevertAsked, member: str
) -> ReadReply[RevertAnswer]:
    try:
        answer = revert_call.read_reply(data, asked)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), revert_call.WHAT) from None
    acted_on = (member,) if answer.answer in WROTE else ()
    return ReadReply(answer, answer.answer is Revert.COULDNT_CHECK, acted_on)


def _read_checks(given: Given, data: object, commit: str) -> ReadReply[MemberChecks]:
    checks = member_checks_call.read_reply(data, commit)
    couldnt_check = checks.answer is Answer.COULDNT_CHECK
    if couldnt_check and checks.reason not in member_checks_call.ITS_OWN:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, checks.reason, member_checks_call.WHAT)
    return ReadReply(checks, couldnt_check and checks.reason not in SETTLES)


def _read_put(
    given: Given, data: object, commit: str, merged: str, member: str
) -> ReadReply[PutAnswer]:
    try:
        answer = put_call.read_reply(data, commit, merged)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), PUT_WHAT) from None
    acted_on = (member,) if answer.answer in put_call.HOLDS_A_COMMIT else ()
    return ReadReply(answer, answer.answer is Put.COULDNT_CHECK, acted_on)


class NoMemberError(WorkSaysWhyError):
    """The work names no member, so there's nothing the rollback may act on."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "the rollback has no member to act on: the work names none")


class UnplacedStuckError(WorkSaysWhyError):
    """Work stuck at Watch and report names a call that isn't one of the rollback's."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "the call the work is stuck on has no place in the rollback's chain")
