"""The round branches: each one this work's record names is deleted, while its head is SDS's commit.

The branches are `Given.round_branches`, one for each `Made` of this work whose candidate holds a
commit, named by `round_branch` (D-141). For each, in round order, the stage asks the GitHub module
to delete it at that commit, and the call's name says what it will delete before it does (rule 25).
It may act on and delete that branch alone. Deleted acted on and deleted the branch; left, already
gone, and couldn't check acted on nothing. Each branch's part of the done line names it and what
happened to it: deleted, left with the head GitHub reports, or already gone (D-148).
"""

from typing import Final

from sds.modules.github import branch_delete_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.stage_contract import Given, Returned, RoundBranch
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, asked

TRIES_USED: Final = (
    f"the GitHub module couldn't check the branch delete in any of its {TRIES} tries"
)


def deleted(given: Given) -> Returned | tuple[str, ...]:
    """The call to give back while a branch's delete has no answer; then what each delete did."""
    said = []
    for each in given.round_branches():
        answer = asked(given, _delete(each), lambda data, each=each: _read(given, data, each))
        if isinstance(answer, Returned):
            return answer
        said.append(_said(each, answer))
    return tuple(said)


def deletes_answered(given: Given) -> bool:
    """Whether every round branch's delete has its answer, so only the read can be left. The
    conveyor reads the footprint's Release part only then: a delete needs none (D-148)."""
    return not isinstance(deleted(given), Returned)


def _delete(each: RoundBranch) -> Ask:
    return Ask(
        name=asked_to_delete(each.branch, each.commit),
        what=branch_delete_call.WHAT,
        module=GITHUB,
        ask=branch_delete_call.ask(each.branch, each.commit),
        may_act_on=(each.branch,),
        may_delete=(each.branch,),
        line="the GitHub module is asked to delete a round branch while its head is SDS's commit",
        tries_used=TRIES_USED,
    )


def _read(given: Given, data: object, each: RoundBranch) -> ReadReply[DeleteAnswer]:
    try:
        answer = branch_delete_call.read_reply(data, each.branch, each.commit)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), branch_delete_call.WHAT) from None
    gone = (each.branch,) if answer.answer is BranchDelete.DELETED else ()
    return ReadReply(answer, answer.answer is BranchDelete.COULDNT_CHECK, gone, gone)


def _said(each: RoundBranch, answer: DeleteAnswer) -> str:
    if answer.answer is BranchDelete.LEFT:
        return (
            f"the round branch {each.branch} was left, since its head is {answer.head}, "
            f"not SDS's commit {each.commit}"
        )
    if answer.answer is BranchDelete.ALREADY_GONE:
        return f"the round branch {each.branch} was already gone"
    return f"the round branch {each.branch} was deleted"
