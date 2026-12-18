"""The rollback after a failed health read, for an app that wasn't failing before the merge (D-154),
or one SDS can't say was, after the Warden's retry (D-157 A).

When the health read after the set time fails (`health_after`), and this round's candidate holds no
statement, the stage asks for the rollback when the app passed its health read before Release's
merge (`sds.release.failing_before`), or when that couldn't be checked and the Warden has retried
the health read; `health_after.FailedHealth.rolls_back` is the one home of that. The stage asks the
GitHub module's revert writer to roll the default branch back: one revert commit on the merged
commit whose files are those of the commit before the merge. The merged commit is the one Release's
write put on the default branch (`read_again.merged_commit_of`): the candidate's commit, or the
merge commit of its pull request, whose first parent is the candidate's base. The commit before the
merge is the candidate's base (`read_again.merged_candidate`). The writer, never a model,
writes it, and refuses with no write when the default branch moved off the merged commit, or the
merged commit's first parent isn't the commit before the merge. The call may
act on the work's member alone and delete nothing (rule 25).

Done and already there go on with the revert commit the reply names, read from the record on every
step (rule 21), to its deploy and its check (`revert_deploy`), and, once the app reports it, to
the hold (rule 36). Refused, for any reason, writes nothing, and gives the work out as stuck on the
reply that holds the refusal, with a line that holds none of GitHub's words (D-154 addition 2).
The reply is read only when the module itself gave it, and strictly (rule 30); the module's own
couldn't check is asked again up to `this_round.TRIES` tries, then raised by name. Nothing here asks
Release or Make again (rule 36).

After the Warden's retry of stuck work, the call the stuck entry names and every call after it are
asked again under new names (`this_round.chain_after_retries`); the calls before it keep their kept
replies (D-158). A retry of a refused rollback asks it again, and the writer writes only while the
head is the merged commit. A retry of a moved head or a refused deploy keeps the written revert's
reply (D-162), and reads the head again before the deploy is asked again; the revert's
running-commit read after it is asked again too. The running-commit read of the merged commit and
the health read keep their names, so the failed health check stands. The Warden's retry of a
failed health read SDS can't say was failing before the merge names the health read's reply, which
no step of `CHAIN` holds, so it renames nothing, and the rollback's calls keep their first names.

`revert_written` tells, for the Warden's close of stuck work, where the rollback stood, by the step
of `CHAIN` the stuck call names under its name in the round: the one home of that reading
(`sds.orchestrator.stage_account`).
"""

from typing import Final

from sds.members_and_directives.footprint import Deploys
from sds.modules.github import revert_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.revert_answers import Revert, RevertAnswer
from sds.modules.github.revert_writer import Rollback
from sds.orchestrator.entries import Outcome
from sds.orchestrator.place import first_entry
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES, chain_after_retries, try_name
from sds.watch_and_report.calls import Answered, Ask, CouldntCheckError, ReadReply, answered
from sds.watch_and_report.read_again import merged_candidate, merged_commit_of
from sds.watch_and_report.revert_deploy import (
    REVERT_DEPLOY,
    REVERT_HEAD,
    REVERT_READ,
    Names,
    revert_deployed,
)

# The call's name is what it asks.
REVERT: Final = "the merged commit rolled back on the default branch after the failed health check"
TRIES_USED: Final = f"the GitHub module couldn't check the rollback in any of its {TRIES} tries"
WROTE: Final = frozenset({Revert.DONE, Revert.ALREADY_THERE})
REFUSED_LINE: Final = (
    "the app failed its health check after the release, and the rollback was refused, so nothing "
    "was written, and the app is still running the failed release: the work is stuck at Watch and "
    "report"
)
# The rollback's chain of calls, a step to each retry: the head read guards the deploy (D-140), so a
# retry of the deploy reads the head again.
CHAIN: Final = ((REVERT,), (REVERT_HEAD, REVERT_DEPLOY), (REVERT_READ,))
# The steps of `CHAIN` work can be stuck on: the rollback's write, and the revert's deploy.
WRITE_STEP, DEPLOY_STEP = 0, 1


def reverted(given: Given, part: Deploys) -> Returned:
    """The rollback's call, given back until it has its answer; then, for a revert written, the
    revert's deploy and its check, which end in the hold. A refusal gives the work out as stuck on
    its reply."""
    member = _member(given)
    revert, *after = chain_after_retries(given, CHAIN)
    found = _written(given, revert, member)
    if isinstance(found, Returned):
        return found
    if found.answer.why is not None:
        return Returned(Outcome.STUCK, REFUSED_LINE, stuck_on=found.name)
    assert found.answer.commit is not None
    return revert_deployed(given, part, member, found.answer.commit, Names(*after))


def revert_written(given: Given, stuck_on: str) -> str | None:
    """Where the rollback stood when the work was given out as stuck on the call named `stuck_on`,
    told by the step of `CHAIN` that names it, by any try's name, under its name in this round:
    None, stuck on the rollback, so the revert wasn't written; otherwise the revert commit its kept
    reply names, stuck on the head read before the revert's deploy or on the deploy, so the revert
    was written and wasn't deployed. A name neither step holds, or a written step whose rollback
    reply names no revert, raises `UnplacedStuckError`."""
    names = chain_after_retries(given, CHAIN)
    steps = [at for at, step in enumerate(CHAIN) for _ in step]
    step = next(
        (
            at
            for at, name in zip(steps, names, strict=True)
            if stuck_on in (try_name(name, number) for number in range(1, TRIES + 1))
        ),
        None,
    )
    if step == WRITE_STEP:
        return None
    if step == DEPLOY_STEP:
        found = _written(given, names[WRITE_STEP], _member(given))
        if not isinstance(found, Returned) and found.answer.commit is not None:
            return found.answer.commit
    raise UnplacedStuckError(given.work)


def _written(given: Given, revert: str, member: str) -> Returned | Answered[RevertAnswer]:
    """The rollback's call named `revert`, given back until it has its answer; then its answer."""
    rollback = _rollback(given)
    ask = _revert(revert, rollback, member)
    return answered(given, ask, lambda data: _read(given, data, rollback, member))


def _rollback(given: Given) -> Rollback:
    candidate = merged_candidate(given)
    assert candidate.base is not None
    return Rollback(given.work, merged_commit_of(given), candidate.base)


def _member(given: Given) -> str:
    first = first_entry(given.work, given.entries)
    if first is None:
        raise NoMemberError(given.work)
    return first.member


def _revert(name: str, rollback: Rollback, member: str) -> Ask:
    return Ask(
        name=name,
        what=revert_call.WHAT,
        module=GITHUB,
        ask=revert_call.ask(rollback.work, rollback.merged, rollback.before),
        may_act_on=(member,),
        may_delete=(),
        line="the GitHub module is asked to roll the merged commit back on the default branch",
        tries_used=TRIES_USED,
    )


def _read(given: Given, data: object, rollback: Rollback, member: str) -> ReadReply[RevertAnswer]:
    try:
        answer = revert_call.read_reply(data, rollback)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), revert_call.WHAT) from None
    acted_on = (member,) if answer.answer in WROTE else ()
    return ReadReply(answer, answer.answer is Revert.COULDNT_CHECK, acted_on)


class NoMemberError(WorkSaysWhyError):
    """The work names no member, so there's nothing the rollback may act on."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "the rollback has no member to act on: the work names none")


class UnplacedStuckError(WorkSaysWhyError):
    """Work stuck at Watch and report names a call that isn't the rollback, the head read before the
    revert's deploy, or the revert's deploy, or names one of the last two and the record holds no
    revert the rollback wrote."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "the call the work is stuck on has no place in the rollback's chain")
