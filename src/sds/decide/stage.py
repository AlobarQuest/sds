"""Decide's stage: it decides on the stored proposal version, by the door the work came in at.

For work the client asked for, it asks the client to answer the version; no directive approves such
work (HQ decision D-118). On the client's approval of that version it's done, with a line that names
the client. On the client's refusal nothing was needed, with a line that names the version and its
fingerprint; the conveyor then accounts for each later stage and finishes the work (HQ decision
D-119). To try again, the client sends a new request, which is new work.

For work that came in because something happened, a module wrote the version: the one that reported
the fact, or for a rotation the secret store module. The version holds the work's kind of change.
The stage reads what's known of the version's member through its reader, and asks what covers that
kind. Covered, it's done, with a line that names the version, its fingerprint, and each directive's
kind and house rule's number that covers; the approval is a house rule's when any house rule covers,
since house rule 7 applies whether or not the client has a directive, and a directive's otherwise. A
version that names no member is the client's instance's own work, a rotation (HQ's answer to B2,
2026-12-16): no member's directives are read, and the house rules that cover its kind approve it:
house rules 1 and 2, or house rule 2 alone when the Warden asked for the rotation. That approval is
a machine's too (rule 31): the work's first entry says who asked. Not covered, because the house
rule that covers its kind is turned off for the member, such as a restart or a backup that came in
just before the switch, nothing was needed: the line names the rule, the client isn't asked, and
nothing was changed. Otherwise, not covered, it asks the client, as for a request. Once the client
has answered after that call, their answer decides, as for a request, and what covers isn't read
again: a directive that covers by then neither overrides their refusal nor stands in for their
approval. An answer with no call before it is an error by name; the "add an answer" path never adds
one.

It reads only the record and, for work that came in because something happened, its reader. The
client's answer is an `Answered` entry, added by the "add an answer" path, and it's the approval:
the stage gives a client's done line only from it, and only when its fingerprint is the one computed
from the stored version. A reply to the stage's call is never an approval. The client's answer ends
the call (`sds.orchestrator.place`), so the next step runs the stage again; for a request, an answer
kept before the stage first runs means no call is made.

The conveyor reminds the client, and expires the version once the wait passes Decide's time limit
(`sds.decide.expiry`, rule 21). An expiry that comes before any answer in the round gives Decide's
"nothing was needed" line, naming the version and its fingerprint, and the work ends as a refusal
ends it (D-119). An answer kept after it has no effect (`sds.decide.answering`).

For a version its door doesn't allow, a kind SDS's code doesn't declare, and an answer that isn't
the stored version's, the stage raises an error by name in place of an outcome, and adds no line. So
does a fact it needs that can't be read: that's couldn't check, never "not covered". No error or
line repeats an answer's reason.
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.decide.answering import CantAnswer, standing_of
from sds.decide.whats_known import NothingStored, ReadsWhatsKnown
from sds.members_and_directives.coverage import Coverage, Known, Unread, what_covers
from sds.members_and_directives.directives import Directive, KindOfChange
from sds.members_and_directives.house_rules import HouseRule
from sds.members_and_directives.kinds_of_change import house_rules_covering
from sds.members_and_directives.people import Member
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.entries import Answer, Answered, Expired, Outcome, Proposed
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.place import proposed_here, rotation_of, where_it_stands
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint

APPROVAL_CALL: Final = "approval"


class CouldntCheckError(WorkSaysWhyError):
    """A fact the stage needs can't be read. The message says which, and `detail`, a reason the
    stage was given, goes in the message only."""

    def __init__(self, work: str, what: str, detail: str = "") -> None:
        super().__init__(work, f"Decide couldn't check, because {what}", detail)


class VersionNotOfTheDoorError(WorkSaysWhyError):
    """The stored version's writer isn't the one its door allows: a module, for work that came in
    because something happened, and a model or the Warden for a request."""

    def __init__(self, work: str, stored: Proposed, door: Door) -> None:
        super().__init__(
            work,
            f"proposal version {stored.number} is by {stored.by.kind.value}, and the work came in "
            f"because {door.value}",
        )


class UndeclaredKindError(WorkSaysWhyError):
    """The stored version's kind of change isn't one SDS's code declares. The kind, which a model
    can write, goes in the message only."""

    def __init__(self, work: str, stored: Proposed) -> None:
        super().__init__(
            work,
            f"proposal version {stored.number}'s kind of change isn't declared",
            f": {stored.version.kind!r}",
        )


class AnsweredWithNoCallError(WorkSaysWhyError):
    """The record holds the client's answer to work that came in because something happened, with
    no call from Decide to the client before it in its round."""

    def __init__(self, work: str) -> None:
        super().__init__(
            work,
            "the client's answer to work that came in because something happened has no call "
            "before it",
        )


class NotTheStoredVersionError(WorkSaysWhyError):
    """The answer's or the expiry's fingerprint isn't the one computed from the stored version."""

    def __init__(self, work: str, number: int, what: str = "answer") -> None:
        super().__init__(work, f"the {what}'s fingerprint isn't proposal version {number}'s")


class ReplyIsNotAnApprovalError(WorkSaysWhyError):
    """A station replied to the call to the client, and the client hasn't answered."""

    def __init__(self, work: str) -> None:
        super().__init__(work, f"a reply to the call {APPROVAL_CALL} is never an approval")


@dataclass(frozen=True, kw_only=True)
class DecideStage:
    """`kinds` are the kinds of change SDS's code declares. `reads` gives what's known of a member,
    for work that came in because something happened."""

    stage: ClassVar[Stage] = Stage.DECIDE
    kinds: frozenset[KindOfChange] = frozenset()
    reads: ReadsWhatsKnown = NothingStored()

    def run(self, given: Given) -> Returned:
        door = _door(given)
        stored = _stored_version(given, door)
        expired = _expired_before_an_answer(given, stored)
        if expired is not None:
            return expired
        answer = _answer_to(given, stored)
        if answer is not None:
            return _judged(given, stored, answer)
        if door is Door.SOMETHING_HAPPENED:
            return self._by_what_covers(given, stored)
        return _call_the_client(given, stored)

    def _by_what_covers(self, given: Given, stored: Proposed) -> Returned:
        kind = next((each for each in self.kinds if each.name == stored.version.kind), None)
        if kind is None:
            raise UndeclaredKindError(given.work, stored)
        if stored.version.member is None:
            # The client's instance's own work, which names no member: only a house rule covers it.
            rotation = rotation_of(given.work, given.entries)
            asked = rotation is not None and rotation.the_warden_asked
            rules = house_rules_covering(kind, the_warden_asked=asked)
            return _covered(stored, rules) if rules else _call_the_client(given, stored)
        member, known = self._whats_known(given, stored, stored.version.member)
        covers = what_covers(member, kind, known)
        if covers.answer is Coverage.COULDNT_CHECK:
            what = "what covers the work can't be read"
            raise CouldntCheckError(given.work, what, f": {covers.reason}")
        if covers.answer is Coverage.NOT_COVERED:
            if covers.turned_off:
                return _switched_off(stored, covers.turned_off)
            return _call_the_client(given, stored)
        return _covered(stored, covers.by)

    def _whats_known(self, given: Given, stored: Proposed, name: str) -> tuple[Member, Known]:
        """What the reader gives back for the version's member, checked before it's used."""
        names = (stored.version.client, name)
        match self.reads.read(*names):
            case Unread(reason=reason):
                raise CouldntCheckError(given.work, "what's known of the member", f": {reason}")
            case (Member() as member, Known() as known):
                if (member.client.name, member.name) != names:
                    raise CouldntCheckError(given.work, "what's known is of another member")
                return member, known
            case _:
                raise CouldntCheckError(given.work, "what's known isn't a member and its parts")


def _door(given: Given) -> Door:
    place = where_it_stands(given.work, given.entries)
    if place is None:
        raise CouldntCheckError(given.work, "where the work stands couldn't be read")
    if place.door is None:
        raise CouldntCheckError(given.work, DOOR.unread)
    return place.door


def _stored_version(given: Given, door: Door) -> Proposed:
    """The proposal version stored for this round, written by whom its door allows."""
    stored = proposed_here(given.entries, Stage.PROPOSE, given.round)
    if stored is None:
        raise CouldntCheckError(given.work, f"no proposal version of round {given.round} is stored")
    by_a_module = stored.by.kind is ActorKind.MODULE
    if by_a_module is not (door is Door.SOMETHING_HAPPENED):
        raise VersionNotOfTheDoorError(given.work, stored, door)
    return stored


def _covered(stored: Proposed, by: tuple[Directive | HouseRule, ...]) -> Returned:
    """Decide's done line: a house rule's approval when any house rule covers, a directive's
    otherwise. It names the version, its fingerprint, and what covers, and nothing from the fact."""
    rules = [each.number for each in by if isinstance(each, HouseRule)]
    kinds = [each.kind.name for each in by if isinstance(each, Directive)]
    named = [f"a directive for {name!r}" for name in kinds] + [f"house rule {n}" for n in rules]
    approval = Approval.A_HOUSE_RULE if rules else Approval.A_DIRECTIVE
    return Returned(
        Outcome.DONE,
        f"proposal version {stored.number} ({fingerprint(stored.version)}) is covered by "
        + ", ".join(named),
        facts=(APPROVED_BY.said(approval),),
    )


def _switched_off(stored: Proposed, rules: tuple[HouseRule, ...]) -> Returned:
    """Decide's "nothing was needed" line for work that only a house rule turned off for the member
    would have covered. It names the version, its fingerprint, and the rule."""
    named = " and ".join(f"house rule {rule.number}" for rule in rules)
    return Returned(
        Outcome.NOTHING_NEEDED,
        f"{named} is switched off for the member, so nothing was changed under proposal version "
        f"{stored.number} ({fingerprint(stored.version)})",
    )


def _judged(given: Given, stored: Proposed, answer: Answered) -> Returned:
    """Decide's line from the client's answer, at either door: done, naming the client, on their
    approval; nothing needed, naming the version and its fingerprint, on their refusal."""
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


def _expired_before_an_answer(given: Given, stored: Proposed) -> Returned | None:
    """Decide's "nothing was needed" line, naming the version and its fingerprint, when the round's
    first expiry or answer, in the record's order, is the version's expiry (rule 21): the work ends
    as a refusal ends it (D-119). None when an answer comes first, or nothing has expired."""
    first = next(
        (
            entry
            for entry in given.entries
            if isinstance(entry, (Answered, Expired)) and entry.round == given.round
        ),
        None,
    )
    if not isinstance(first, Expired):
        return None
    computed = fingerprint(stored.version)
    if (first.number, first.fingerprint) != (stored.number, computed):
        raise NotTheStoredVersionError(given.work, stored.number, "expiry")
    return Returned(
        Outcome.NOTHING_NEEDED,
        f"proposal version {stored.number} ({computed}) expired unanswered",
    )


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
    if standing is CantAnswer.NOT_ASKED:
        raise AnsweredWithNoCallError(given.work)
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
