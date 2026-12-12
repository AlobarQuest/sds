"""The rollback after a failed health read, for an app that wasn't failing before the merge (D-154).

When the health read after the set time fails (`health_after`), the app passed its health read
before Release's merge (`sds.release.failing_before`), and this round's candidate holds no
statement, the stage asks the GitHub module's revert writer to roll the default branch back: one
revert commit on the merged commit whose files are those of the commit before the merge. Both
commits are this round's candidate's, its commit and its base (`read_again.merged_candidate`). The
writer, never a model, writes it, and refuses with no write when the default branch moved off the
merged commit, or the merged commit's first parent isn't the commit before the merge. The call may
act on the work's member alone and delete nothing (rule 25).

Done and already there raise `RevertWrittenError`, naming the revert commit: its deploy and its
check aren't built yet, so the work waits at Watch and report and is alerted past its limit (rule
21). Refused raises `RevertRefusedError`: nothing was written, and stuck work at Watch and report
isn't built yet. The reply is read only when the module itself gave it, and strictly (rule 30); the
module's own couldn't check is asked again up to `this_round.TRIES` tries, then raised by name.
Nothing here asks Release or Make again (rule 36).
"""

from typing import Final

from sds.modules.github import revert_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.revert_answers import Revert, RevertAnswer, Why
from sds.modules.github.revert_writer import Rollback
from sds.orchestrator.place import first_entry
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, asked
from sds.watch_and_report.read_again import merged_candidate

# The call's name is what it asks.
REVERT: Final = "the merged commit rolled back on the default branch after the failed health check"
TRIES_USED: Final = f"the GitHub module couldn't check the rollback in any of its {TRIES} tries"
WROTE: Final = frozenset({Revert.DONE, Revert.ALREADY_THERE})


def rolls_back(given: Given, failing_before: bool | None) -> bool:
    """Whether a failed health read asks for the rollback: the app wasn't failing before the merge,
    and this round's candidate holds no statement."""
    return failing_before is False and not merged_candidate(given).statement


def reverted(given: Given) -> Returned:
    """The rollback's call, given back until it has its answer. Every answer raises by name."""
    member = _member(given)
    rollback = _rollback(given)
    ask = _revert(rollback, member)
    answer = asked(given, ask, lambda data: _read(given, data, rollback, member))
    if isinstance(answer, Returned):
        return answer
    if answer.why is not None:
        raise RevertRefusedError(given.work, given.round, answer.why, answer.githubs_reason)
    assert answer.commit is not None
    raise RevertWrittenError(given.work, given.round, answer.commit)


def _rollback(given: Given) -> Rollback:
    candidate = merged_candidate(given)
    assert candidate.commit is not None and candidate.base is not None
    return Rollback(given.work, candidate.commit, candidate.base)


def _member(given: Given) -> str:
    first = first_entry(given.work, given.entries)
    if first is None:
        raise NoMemberError(given.work)
    return first.member


def _revert(rollback: Rollback, member: str) -> Ask:
    return Ask(
        name=REVERT,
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


class RevertWrittenError(Exception):
    """The app failed its health check after the release, and the GitHub module wrote the revert
    commit, or a run before had. Its deploy and its check aren't built yet, so the work waits."""

    def __init__(self, work: str, round: int, commit: str) -> None:
        self.work = work
        self.round = round
        self.commit = commit
        super().__init__(
            f"{work}: the app failed its health check after the release in round {round}, and SDS "
            f"wrote the revert commit {commit} on the default branch; the revert's deploy and its "
            "check aren't built yet"
        )


class RevertRefusedError(Exception):
    """The app failed its health check after the release, and the GitHub module refused the
    rollback, writing nothing. `githubs_reason` is GitHub's own message, scrubbed and bounded, as
    the answer holds it; the text never repeats it."""

    def __init__(self, work: str, round: int, why: Why, githubs_reason: str | None) -> None:
        self.work = work
        self.round = round
        self.why = why
        self.githubs_reason = githubs_reason
        super().__init__(
            f"{work}: the app failed its health check after the release in round {round}, and the "
            f"rollback was refused, so nothing was written, because {why.value}; stuck work at "
            "Watch and report isn't built yet"
        )


class NoMemberError(Exception):
    """The work names no member, so there's nothing the rollback may act on."""

    def __init__(self, work: str) -> None:
        super().__init__(f"{work}: the rollback has no member to act on: the work names none")
