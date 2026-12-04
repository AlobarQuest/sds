"""Decide's stage: for work the client asked for, it asks the client to answer the stored proposal
version. On the client's approval of that version it's done, with a line that names the client. On
the client's refusal nothing was needed, with a line that names the version and its fingerprint; the
conveyor then accounts for each later stage and finishes the work (HQ decision D-119). To try again,
the client sends a new request, which is new work.

It reads only the record. The client's answer is an `Answered` entry, added by the "add an answer"
path, and it's the approval: the stage gives a done line only from it, and only when its
fingerprint is the one computed from the stored version. A reply to the stage's call is never an
approval. The client's answer ends the call (`sds.orchestrator.place`), so the next step runs the
stage again; an answer kept before the stage first runs means no call is made.

What Decide takes in for work that came in because something happened isn't settled (HQ decision
D-118). For it, and for an answer that isn't the stored version's, the stage raises an error by name
in place of an outcome, and adds no line. So does a fact it needs that can't be read: that's
couldn't check. No error or line repeats an answer's reason.
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.decide.answering import door_refusal, standing_of
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Answer, Answered, Outcome, Proposed
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.place import proposed_here, where_it_stands
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint

APPROVAL_CALL: Final = "approval"


class CouldntCheckError(Exception):
    """A fact the stage needs can't be read. The message says which."""

    def __init__(self, work: str, what: str) -> None:
        super().__init__(f"{work}: Decide couldn't check, because {what}")


class SomethingHappenedNotSettledError(Exception):
    """The work came in because something happened: what Decide takes in for it isn't settled."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: what Decide takes in for work that something happened to start isn't settled"
        )


class NotTheStoredVersionError(Exception):
    """The answer's fingerprint isn't the one computed from the stored version."""

    def __init__(self, work: str, number: int) -> None:
        super().__init__(f"{work}: the answer's fingerprint isn't proposal version {number}'s")


class ReplyIsNotAnApprovalError(Exception):
    """A station replied to the call to the client, and the client hasn't answered."""

    def __init__(self, work: str) -> None:
        super().__init__(f"{work}: a reply to the call {APPROVAL_CALL} is never an approval")


@dataclass(frozen=True)
class DecideStage:
    stage: ClassVar[Stage] = Stage.DECIDE

    def run(self, given: Given) -> Returned:
        stored = _stored_version(given)
        answer = _answer_to(given, stored)
        if answer is None:
            return _call_the_client(given, stored)
        computed = fingerprint(stored.version)
        if answer.fingerprint != computed:
            raise NotTheStoredVersionError(given.work, stored.number)
        if answer.answer is Answer.REFUSE:
            return Returned(
                Outcome.NOTHING_NEEDED,
                f"the client refused proposal version {stored.number} ({computed})",
            )
        return Returned(
            Outcome.DONE,
            f"the client approved proposal version {stored.number}",
            facts=(APPROVED_BY.said(Approval.THE_CLIENT),),
        )


def _stored_version(given: Given) -> Proposed:
    """The proposal version stored for this round, of work the client asked for."""
    place = where_it_stands(given.work, given.entries)
    if place is None:
        raise CouldntCheckError(given.work, "where the work stands couldn't be read")
    door = door_refusal(place)
    if isinstance(door, CouldntRead):
        raise CouldntCheckError(given.work, door.reason)
    if door is not None:
        raise SomethingHappenedNotSettledError(given.work)
    stored = proposed_here(given.entries, Stage.PROPOSE, given.round)
    if stored is None:
        raise CouldntCheckError(given.work, f"no proposal version of round {given.round} is stored")
    return stored


def _answer_to(given: Given, stored: Proposed) -> Answered | None:
    """The client's answer kept for the stored version, judged by the entries before it. None: no
    answer is in the record for this round."""
    answers = [
        entry
        for entry in given.entries
        if isinstance(entry, Answered) and entry.round == given.round
    ]
    if not answers:
        return None
    kept = next((entry for entry in answers if entry.number == stored.number), None)
    if kept is None:
        raise CouldntCheckError(given.work, "the answer in the record is to no stored version")
    standing = standing_of(given.entries, kept)
    if not isinstance(standing, Answered):
        why = "it can't be read" if standing is None else standing.value
        raise CouldntCheckError(given.work, f"the answer in the record has no effect: {why}")
    return standing


def _call_the_client(given: Given, stored: Proposed) -> Returned:
    replies = given.replies()
    if any((entry.round, entry.name) == (given.round, APPROVAL_CALL) for entry in replies):
        raise ReplyIsNotAnApprovalError(given.work)
    call = PersonCall(
        name=APPROVAL_CALL,
        ask=f"Approve or refuse proposal version {stored.number}.",
        of=ActorKind.PERSON_AT_THE_CLIENT,
    )
    return Returned(Outcome.CALL, "the client is asked to answer the proposal version", call=call)
