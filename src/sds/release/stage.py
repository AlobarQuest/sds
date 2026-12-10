"""Release's stage, up to the write's reply: this round's candidate, put on the default branch.

Release runs only on the acceptance the work's door calls for (rule 10). The stage reads the door
from Intake's line. Work someone asked for needs the client's `Accepted` in this round, after
Verify's line, or, in a rebuilt round, SDS's `AcceptedAsTheSameChange` in this round (D-136). Work
something happened to start needs SDS's check's `AcceptedByCheck` in this round. One door's
acceptance never stands in for the other's, and a door that can't be read is refused by name.

It puts live this round's candidate, the one Verify checked (rule 27): Verify's line in this round
says done, and Make's `Made` is in the record. Release reached with nothing made, a candidate with
no commit, a candidate with a statement, whose acts aren't built (D-121), and a work that names no
member are each refused by name, with no call. Putting the files alone live would be a partial
Release.

For a member whose default branch doesn't require a pull request, Release moves the branch forward
to the candidate's commit. Until this round's reply is in the record, the stage gives back one call
to the GitHub module: put the candidate's commit on the default branch while it's at the candidate's
base, the commit Verify saw. It may act on the work's member and delete nothing (rule 25). A reply
from another round never answers it. The stage reads the latest try's reply in this round
(`this_round.tries`).

The reply is read only when the module itself replied: SDS doesn't take a person's word that a merge
landed (rule 16). It's read strictly, and a reply about another candidate or base is couldn't check
(rule 30). Done and already there acted on the member alone; the other answers acted on nothing.
When the module itself answers couldn't check, the stage asks the write again, with the same ask,
up to `this_round.TRIES` tries (rule 21). That's safe because the module answers already there for
a merge that landed. After the last try's couldn't check, it raises `CouldntCheckError` by name. A
reply a person gave, one that can't be read, and every other answer are never asked again.

After done or already there, this round's write landed (`merged_in_this_round`), and what Release
gives out is the member's footprint Release part's, which the conveyor reads then and passes in
(D-134). For an app that doesn't deploy, Release's done line names the candidate's commit, the one
Verify checked (rule 27), never the commit the reply names, which can be a later one. For an app
that deploys, the deploy and its check of the running commit aren't built, so it raises an error by
name. With no part passed in, it raises an error by name: the stage never reads one.

GitHub's refusal because the default branch moved gives a failed line, with the fact that says so,
and no call: the work goes round again at Make. GitHub's own refusal gives the work out as stuck
(D-127), naming the call whose reply holds the refusal, so the work stops at Release and comes to
the Warden. After the Warden's retry, the call's name is `PUT` followed by the retry's number, so
the reply to the refused call isn't read again, and each retry has `this_round.TRIES` tries of its
own. Each error names the work and its case, and nothing Release gives back holds the reply's text,
its reason, or GitHub's words (rule 23).
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import DoesntDeploy
from sds.modules.github import put_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.write_answers import Put, PutAnswer, Why
from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import (
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    Entry,
    Outcome,
    Replied,
    StageLine,
)
from sds.orchestrator.kind_of_work import DOOR, WHY_RELEASE_FAILED, Door, WhyReleaseFailed
from sds.orchestrator.place import first_entry, retried_here, where_it_stands
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, Tries

# The call's name is what it asks.
PUT: Final = put_call.ASKED

BY_THE_CLIENT_MISSING: Final = (
    "work someone asked for has no acceptance by the client in this round, after Verify's line"
)
BY_THE_CHECK_MISSING: Final = (
    "work something happened to start has no acceptance by SDS's check in this round"
)

NOTHING_MADE: Final = "Make made nothing in this round"
VERIFY_NOT_DONE: Final = "Verify's line in this round isn't done"
NO_COMMIT: Final = "the candidate has no commit"
A_STATEMENT: Final = "the candidate has a statement, and its acts aren't built"
NO_MEMBER: Final = "the work names no member"

THE_DEPLOY: Final = "Release's deploy and its check of the running commit aren't built"
DOESNT_DEPLOY: Final = "is on the default branch, and the member's app doesn't deploy from it"
MOVED_LINE: Final = "the default branch moved after Verify"
STUCK_LINE: Final = "GitHub refused the write for its own reason, so the work is stuck at Release"
TRIES_USED: Final = f"the GitHub module couldn't check the write in any of its {TRIES} tries"


class NotAcceptedError(Exception):
    """The work doesn't hold the acceptance its door calls for, in this round."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(f"{work}: Release isn't accepted: {case}")


class NotReleasableError(Exception):
    """This round's candidate can't be put live whole, so no call is made."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(f"{work}: Release can't put this round's candidate live: {case}")


class NotByTheModuleError(Exception):
    """A person, or anyone but the module itself, replied to the write (rule 16)."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: the write's reply isn't by the GitHub module itself, and SDS doesn't take "
            "a person's word that a merge landed"
        )


class CouldntCheckError(Exception):
    """The write's reply can't be read, or is about another candidate or base, or the module
    couldn't check the write in any of its tries."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(f"{work}: Release couldn't check the write's reply, because {case}")


class ActedOnError(Exception):
    """The write's reply acted on something other than what its answer acts on (rule 25)."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: the write's reply acted on something other than the work's member alone "
            "for a merge that landed, or nothing for one that didn't"
        )


class BrokenGuaranteeError(Exception):
    """GitHub's write says the candidate isn't built on its base, which Verify's pass proved it is:
    Verify's files read compares the base and the commit, and refuses a commit off its base."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: the write was refused as a candidate not built on the commit Verify saw, "
            "which Verify's pass proved it is"
        )


class NoReleasePartError(Exception):
    """This round's write landed, and the stage was given no footprint Release part to say what
    Release gives out: the conveyor reads it, and the stage never does."""

    def __init__(self, work: str) -> None:
        super().__init__(f"{work}: Release was given no footprint Release part after the merge")


class NotBuiltError(Exception):
    """What Release does after this answer to the write isn't built."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(f"{work}: Release stops at the write's reply: {case}")


@dataclass(frozen=True, kw_only=True)
class ReleaseStage:
    stage: ClassVar[Stage] = Stage.RELEASE

    def run(self, given: Given) -> Returned:
        write = _the_write(given)
        if write.read is None:
            return _put(write.name, write)
        replied, answer = write.read
        again = write.tried.asked_again(answer.answer is Put.COULDNT_CHECK)
        if again is not None:
            return _put(again, write)
        return _after_the_write(given, write.commit, replied, answer)


def merged_in_this_round(given: Given) -> bool:
    """Whether this round's write landed: the latest try's reply is by the module itself, and reads
    as done or already there. While no try has a reply, it's false from the record alone, before
    any acceptance or candidate is read. With a reply in, it's read on `run`'s own path, and raises
    what `run` raises for the same given."""
    if this_round.tries(given, _call_name(given)).replied is None:
        return False
    read = _the_write(given).read
    return read is not None and read[1].answer in put_call.HOLDS_A_COMMIT


@dataclass(frozen=True)
class _Write:
    """This round's write: its call's name, what it puts and on whose branch, its tries, and the
    latest try's reply with its answer, or None while no try has a reply."""

    name: str
    commit: str
    base: str
    member: str
    tried: Tries
    read: tuple[Replied, PutAnswer] | None


def _the_write(given: Given) -> _Write:
    """Release's one path to this round's write: the acceptance, the candidate Verify checked, the
    work's member, and the latest try's reply, read. Each refusal raises by name."""
    _check_accepted(given)
    commit, base = _releasable(given, _candidate(given))
    member = _member(given)
    name = _call_name(given)
    tried = this_round.tries(given, name)
    if tried.replied is None:
        return _Write(name, commit, base, member, tried, None)
    answer = _read(given, tried.replied, member, commit, base)
    return _Write(name, commit, base, member, tried, (tried.replied, answer))


def _call_name(given: Given) -> str:
    """The write's call name in this round: `PUT`, or after the Warden's retries, a name that
    counts them."""
    retries = len(retried_here(given.entries, Stage.RELEASE, given.round))
    return PUT if retries == 0 else f"{PUT}, after the Warden's retry {retries}"


def _put(name: str, write: _Write) -> Returned:
    call = ModuleCall(
        name=name,
        ask=put_call.ask(write.commit, write.base),
        module=MODULE,
        may_act_on=(write.member,),
        may_delete=(),
    )
    return Returned(
        Outcome.CALL,
        "the GitHub module is asked to put the candidate on the default branch",
        call=call,
    )


def _check_accepted(given: Given) -> None:
    place = where_it_stands(given.work, given.entries)
    if place is None or place.door is None:
        raise NotAcceptedError(given.work, DOOR.unread)
    if place.door is Door.SOMEONE_ASKED:
        if not (place.accepted or _in_this_round(given, AcceptedAsTheSameChange)):
            raise NotAcceptedError(given.work, BY_THE_CLIENT_MISSING)
        return
    if not _in_this_round(given, AcceptedByCheck):
        raise NotAcceptedError(given.work, BY_THE_CHECK_MISSING)


def _in_this_round(given: Given, kind: type[Entry]) -> bool:
    return any(isinstance(entry, kind) and entry.round == given.round for entry in given.entries)


def _candidate(given: Given) -> Candidate:
    """This round's candidate, which Verify's done line in this round checked."""
    candidate = this_round.candidate(given)
    if candidate is None:
        raise NotReleasableError(given.work, NOTHING_MADE)
    verified = next(
        (
            entry.outcome
            for entry in given.entries
            if isinstance(entry, StageLine)
            and (entry.stage, entry.round) == (Stage.VERIFY, given.round)
        ),
        None,
    )
    if verified is not Outcome.DONE:
        raise NotReleasableError(given.work, VERIFY_NOT_DONE)
    return candidate


def _releasable(given: Given, candidate: Candidate) -> tuple[str, str]:
    """The candidate's commit and base: what's put on the default branch, and the commit Verify
    saw there."""
    if candidate.commit is None or candidate.base is None:
        raise NotReleasableError(given.work, NO_COMMIT)
    if candidate.statement:
        raise NotReleasableError(given.work, A_STATEMENT)
    return candidate.commit, candidate.base


def _member(given: Given) -> str:
    first = first_entry(given.work, given.entries)
    if first is None:
        raise NotReleasableError(given.work, NO_MEMBER)
    return first.member


def _read(given: Given, replied: Replied, member: str, commit: str, base: str) -> PutAnswer:
    if not this_round.by_the_module(replied):
        raise NotByTheModuleError(given.work)
    try:
        answer = put_call.read_reply(replied.reply.data, commit, base)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread)) from None
    landed = answer.answer in put_call.HOLDS_A_COMMIT
    if replied.reply.acted_on != ((member,) if landed else ()):
        raise ActedOnError(given.work)
    return answer


def _after_the_write(given: Given, commit: str, replied: Replied, answer: PutAnswer) -> Returned:
    """A moved default branch gives a failed line with the fact that says so. GitHub's own refusal
    gives the work out as stuck, on the reply's own call name: after an asked-again try, that's the
    later try's. A candidate refused as off its base, and the last try's couldn't check, raise by
    name. The answers left, done and already there, are a merge that landed, and give what the
    footprint's Release part calls for."""
    if answer.why is Why.CANDIDATE:
        raise BrokenGuaranteeError(given.work)
    if answer.why is Why.BRANCH_MOVED:
        moved = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)
        return Returned(Outcome.FAILED, MOVED_LINE, facts=(moved,))
    if answer.why is Why.GITHUB:
        return Returned(Outcome.STUCK, STUCK_LINE, stuck_on=replied.call_name)
    if answer.answer is Put.COULDNT_CHECK:
        raise CouldntCheckError(given.work, TRIES_USED)
    return _after_the_merge(given, commit)


def _after_the_merge(given: Given, commit: str) -> Returned:
    """`commit` is the candidate's, the one Verify checked (rule 27). The reply's commit can be a
    later one on the default branch, so it's never the one named."""
    part = given.release_part
    if part is None:
        raise NoReleasePartError(given.work)
    if isinstance(part, DoesntDeploy):
        return Returned(Outcome.DONE, f"the candidate's commit {commit} {DOESNT_DEPLOY}")
    raise NotBuiltError(given.work, THE_DEPLOY)
