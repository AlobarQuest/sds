"""The work's branches: each one its record names is deleted while its head is SDS's commit.

The branches are `Given.round_branches`, one for each `Made` of this work whose candidate holds a
commit, named by `round_branch` (D-141), and `Given.revert_branches`, one for each revert this
work's rollbacks wrote. A rollback's branch in this round is left until the default branch holds the
revert, unless the work ended. For each, the round branches first, the stage asks the GitHub module
to delete it at that commit, and the call's name says what it will delete before it does (rule 25).
It may act on and delete that branch alone. Deleted acted on and deleted the branch; left, already
gone, and couldn't check acted on nothing. Each branch's part of the done line names it and what
happened to it: deleted, left with the head GitHub reports, or already gone (D-148).

`branches_left` reads, without asking anything or raising, which branches SDS left, for the
Warden's second close (D-153), and `branches_maybe_left` which it may have left: those of a write
SDS asked for that the record doesn't say it wrote.
"""

from collections.abc import Callable
from typing import Final

from sds.modules.github import branch_delete_call, revert_call, round_write_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.revert_answers import Revert
from sds.modules.github.round_write import RoundWrite
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Replied
from sds.orchestrator.stage_contract import (
    ROLLBACKS_BRANCH,
    ROUND_BRANCH,
    Given,
    Returned,
    RoundBranch,
)
from sds.orchestrator.this_round import TRIES, by_the_module, tries
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, asked
from sds.watch_and_report.revert import stands

TRIES_USED: Final = (
    f"the GitHub module couldn't check the branch delete in any of its {TRIES} tries"
)
# The answers of a round's write that made no branch.
WROTE_NOTHING: Final = frozenset(
    {
        RoundWrite.NOTHING_TO_WRITE,
        RoundWrite.UNWRITABLE,
        RoundWrite.RUNNING,
        RoundWrite.GONE,
        RoundWrite.REFUSED,
    }
)


def deleted(given: Given) -> Returned | tuple[str, ...]:
    """The call to give back while a branch's delete has no answer; then what each delete did."""
    said = []
    for each in _to_delete(given):
        answer = asked(given, _delete(each), lambda data, each=each: _read(given, data, each))
        if isinstance(answer, Returned):
            return answer
        said.append(_said(each, answer))
    return tuple(said)


def deletes_answered(given: Given) -> bool:
    """Whether every branch's delete has its answer, so only the read can be left. The
    conveyor reads the footprint's Release part only then: a delete needs none (D-148)."""
    return not isinstance(deleted(given), Returned)


def branches_left(given: Given) -> tuple[RoundBranch, ...]:
    """Each branch SDS left, a round's or a rollback's: every one with no kept reply to its latest
    delete try that's the module's own, can be read, and says the branch was deleted or was already
    gone. A delete left for another head, one that couldn't check, one never asked or with no reply,
    a person's reply, and a reply that can't be read are each left: SDS didn't delete the branch,
    and it may still be there."""
    return tuple(each for each in all_branches(given) if not _gone(given, each))


def branches_maybe_left(given: Given) -> tuple[tuple[str, str], ...]:
    """What each branch SDS may have left is, and its name, in the record's order: each that a write
    SDS asked for may have made and `all_branches` doesn't name. A write with no reply may have made
    its branch, and so may one whose reply couldn't check, is a person's (rule 16), can't be read,
    or gives a commit no `Made` holds. One whose own reply says it wrote nothing made none."""
    known = {each.branch for each in all_branches(given)}
    replies = {
        (entry.stage, entry.round, entry.name): entry.reply.data
        for entry in given.entries
        if isinstance(entry, Replied) and by_the_module(entry)
    }
    found = (
        _maybe_written(entry.call.ask, replies.get((entry.stage, entry.round, entry.name)))
        for entry in given.entries
        if isinstance(entry, Called)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == GITHUB
    )
    return tuple(dict.fromkeys(each for each in found if each and each[1] not in known))


def _maybe_written(ask: str, data: object) -> tuple[str, str] | None:
    """What the branch is, and its name, that the write `ask` names may have made, by its reply's
    text, `data`, or None with no reply. None when `ask` isn't a write's, or the reply says it wrote
    nothing."""
    written = _asked(round_write_call.asked, ask)
    if written is not None:
        answer = _answered(lambda: round_write_call.read_reply(data, written).answer)
        branch = round_branch(written.work, written.round)
        return None if answer in WROTE_NOTHING else (ROUND_BRANCH, branch)
    rollback = _asked(revert_call.asked, ask)
    if rollback is not None:
        answer = _answered(lambda: revert_call.read_reply(data, rollback).answer)
        return None if answer is Revert.REFUSED else (ROLLBACKS_BRANCH, rollback.branch)
    return None


def _asked[T](read: Callable[[str], T], ask: str) -> T | None:
    try:
        return read(ask)
    except ValueError:
        # Not swallowed: the GitHub module's other asks aren't the one `read` reads.
        return None


def _answered[T](read: Callable[[], T]) -> T | None:
    try:
        return read()
    except CouldntCheck:
        # Not swallowed: with no reply, or one that can't be read, the branch may be left.
        return None


def all_branches(given: Given) -> tuple[RoundBranch, ...]:
    """Each branch SDS wrote for the work: the round branches, then the rollbacks'."""
    return (*given.round_branches(), *given.revert_branches())


def _to_delete(given: Given) -> tuple[RoundBranch, ...]:
    """`all_branches`, without this round's rollback's while its revert waits there for the default
    branch to hold it."""
    waits = not given.ended and stands(given).followed is not True
    return tuple(
        each
        for each in all_branches(given)
        if not (waits and each.round == given.round and each in given.revert_branches())
    )


def _gone(given: Given, each: RoundBranch) -> bool:
    replied = tries(given, asked_to_delete(each.branch, each.commit)).replied
    if replied is None or not by_the_module(replied):
        return False
    try:
        read = _read_answer(replied.reply.data, each)
    except CouldntCheck:
        # Not swallowed: a reply that can't be read is read as left, by this function's rule.
        return False
    if (replied.reply.acted_on, replied.reply.deleted) != (read.acted_on, read.deleted):
        return False
    return read.answer.answer in (BranchDelete.DELETED, BranchDelete.ALREADY_GONE)


def _delete(each: RoundBranch) -> Ask:
    return Ask(
        name=asked_to_delete(each.branch, each.commit),
        what=branch_delete_call.WHAT,
        module=GITHUB,
        ask=branch_delete_call.ask(each.branch, each.commit),
        may_act_on=(each.branch,),
        may_delete=(each.branch,),
        line="the GitHub module is asked to delete a branch while its head is SDS's commit",
        tries_used=TRIES_USED,
    )


def _read(given: Given, data: object, each: RoundBranch) -> ReadReply[DeleteAnswer]:
    try:
        return _read_answer(data, each)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), branch_delete_call.WHAT) from None


def _read_answer(data: object, each: RoundBranch) -> ReadReply[DeleteAnswer]:
    """The reply read strictly (rule 30), and what its answer acted on and deleted. A reply that
    can't be read raises `CouldntCheck`."""
    answer = branch_delete_call.read_reply(data, each.branch, each.commit)
    gone = (each.branch,) if answer.answer is BranchDelete.DELETED else ()
    return ReadReply(answer, answer.answer is BranchDelete.COULDNT_CHECK, gone, gone)


def _said(each: RoundBranch, answer: DeleteAnswer) -> str:
    if answer.answer is BranchDelete.LEFT:
        return (
            f"the {each.what} {each.branch} was left, since its head is {answer.head}, "
            f"not SDS's commit {each.commit}"
        )
    if answer.answer is BranchDelete.ALREADY_GONE:
        return f"the {each.what} {each.branch} was already gone"
    return f"the {each.what} {each.branch} was deleted"
