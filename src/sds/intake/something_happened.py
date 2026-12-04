"""Intake's "something happened" door: a reported fact, checked, is stored in the member's record.

A fact with no kind is stored, and decides nothing else (HQ decision D-102). A fact may hold its
kind of fact and that kind's values. Then the kind's rule, which SDS's code declares, says whether
the fact starts work: when it gives a kind of change, the fact is stored and starts one work, whose
first entry is a `Happened` (HQ decisions D-118 and D-120). Only a module reports a fact with a kind
(rule 22).

What arrives is checked before the record sees it (rule 30): each field is the type it claims and
isn't blank, the time has a zone, a kind is declared and its values are the ones it names, and what
the record would refuse is refused here first, by name. The rule's answer is checked before anything
is stored. No answer repeats what happened or a value.
"""

import json
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final, Protocol

from sds.intake.answers import STORED, IntakeAnswer, Refusal, Taken, couldnt_check, refused, started
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    MEMBER_KEYS,
    WORK_KEYS,
    a_character_it_cant_keep,
    has_a_zone,
    is_text,
    over_a_cap,
    refusal_of,
    refusal_of_adding,
    wrong_or_blank,
)
from sds.intake.kinds_of_fact import CantTellError, KindOfFact, kind_of_change
from sds.intake.members import CantReadMembers, members_in
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Happened
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName, Reported
from sds.record.member_record import MemberRecord

# A work a reported fact starts is named with this first, and no request's name starts with it.
FACTS_WORK: Final = "reported fact: "


@dataclass(frozen=True)
class ReportedFact:
    """A fact as it arrives. Nothing here is checked until the door checks it.

    `fact` is the fact's own name, such as "backup 2026-01-01"; `happened` says what happened.
    `kind` is its kind of fact's name, or None; `values` are that kind's values, as name and text
    pairs, in any order.
    """

    member: MemberName
    fact: str
    happened: str
    by: Actor
    at: datetime
    kind: str | None = None
    values: tuple[tuple[str, str], ...] = ()


class SomethingHappened(Protocol):
    def __call__(
        self,
        record: MemberRecord,
        works: Record,
        members: object,
        facts: object,
        changes: object,
        reported: object,
        /,
    ) -> IntakeAnswer:
        """Store the fact in the member's record and start its work, or say why not.

        `works` is the record of work. `members` is the client's members, as a `Portfolio`, or
        `Unread` with the reason. `facts` and `changes` are the kinds of fact and of change SDS's
        code declares, each a `Declared` list. A fact sent again is stored again, adds nothing, and
        finds the work it started. Stored names that work when there's one.
        `sds.intake.conformance` checks a door.
        """
        ...


def facts_work(member: MemberName, fact: str) -> str:
    """The name of the work a fact starts. No two facts' names are the same."""
    return FACTS_WORK + json.dumps([member.client, member.name, fact], ensure_ascii=False)


def something_happened(
    record: MemberRecord,
    works: Record,
    members: object,
    facts: object,
    changes: object,
    reported: object,
) -> IntakeAnswer:
    """Meets `SomethingHappened`.

    A fact refused for what it holds is refused whatever the members' list says.
    """
    if type(reported) is not ReportedFact:
        return refused(Refusal.NOT_WHOLE, f"it's a {type(reported).__name__}")
    if wrong := _not_whole(reported):
        return refused(Refusal.NOT_WHOLE, wrong)
    named = reported.kind
    declared = None if named is None else _its_kind(facts, changes, named, reported)
    if isinstance(declared, IntakeAnswer):
        return declared
    entry = _entry(reported)
    if isinstance(entry, IntakeAnswer):
        return entry
    try:
        listed = members_in(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is couldn't check, and its reason is the error's.
        return couldnt_check(str(error))
    if entry.member not in listed:
        return refused(Refusal.NOT_A_MEMBER)
    if declared is None:
        return _add(record, entry)
    return _add_and_start(record, works, entry, *declared)


def _not_whole(reported: ReportedFact) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    member, by, kind = reported.member, reported.by, reported.kind
    return wrong_or_blank(
        ("its member", type(member) is MemberName and _names(member, "client", "name")),
        ("its name", is_text(reported.fact)),
        ("what happened", is_text(reported.happened)),
        ("its actor", type(by) is Actor and type(by.kind) is ActorKind and _names(by, "name")),
        ("its time", type(reported.at) is datetime and has_a_zone(reported.at)),
        ("its kind", kind is None or is_text(kind)),
        ("its values", _are_pairs(reported.values) and (kind is not None or not reported.values)),
    )


def _names(holder: object, *names: str) -> bool:
    return all(is_text(getattr(holder, name, None)) for name in names)


def _are_pairs(values: object) -> bool:
    """A tuple of pairs, each named by a text. Whether each value is text is checked by its kind."""
    return type(values) is tuple and all(
        type(pair) is tuple and len(pair) == 2 and type(pair[0]) is str for pair in values
    )


def _its_kind(
    facts: object, changes: object, named: str, reported: ReportedFact
) -> tuple[KindOfFact, Declared[KindOfChange]] | IntakeAnswer:
    """The fact's declared kind, its values checked against it, with the declared kinds of change;
    or the answer that refuses it.

    Until the names are found to be the kind's, no answer names a value, nor the kind.
    """
    if reported.by.kind is not ActorKind.MODULE:
        return refused(Refusal.NOT_BY_A_MODULE)
    if type(facts) is not Declared or type(changes) is not Declared:
        return couldnt_check("the declared kinds of fact and of change aren't each a declared list")
    try:
        kind = facts.named(named)
    except ValueError:
        # Not swallowed: the answer is refused by name. `named`'s message repeats the kind.
        return refused(Refusal.NOT_A_KIND)
    if type(kind) is not KindOfFact:
        return couldnt_check(f"a declared kind of fact is a {type(kind).__name__}")
    names = [name for name, _ in reported.values]
    if sorted(names) != sorted(kind.values):
        return refused(Refusal.NOT_ITS_VALUES)
    texts = [(f"value {name}", text) for name, text in reported.values]
    over = over_a_cap(*((what, text, KEY_TEXT_BYTES) for what, text in texts))
    if over is not None:
        return over
    if wrong := wrong_or_blank(*((f"its {what}", is_text(text)) for what, text in texts)):
        return refused(Refusal.NOT_WHOLE, wrong)
    kept = a_character_it_cant_keep(*texts)
    return (kind, changes) if kept is None else kept


def _entry(reported: ReportedFact) -> Reported | IntakeAnswer:
    """The fact's entry, or what the record would refuse of it, or of the name of its work."""
    try:
        entry = Reported(
            member=reported.member,
            fact=reported.fact,
            happened=reported.happened,
            by=reported.by,
            at=reported.at,
            kind=reported.kind,
            values=reported.values,
        )
        refusal = refusal_of(entry, MEMBER_KEYS)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the fact held.
        return couldnt_check(f"the fact couldn't be read whole: {type(error).__name__}")
    if refusal is not None:
        return refusal
    if entry.kind is not None:
        work = facts_work(entry.member, entry.fact)
        over = over_a_cap(("work's name", work, KEY_TEXT_BYTES))
        if over is not None:
            return over
    return entry


def _add_and_start(
    record: MemberRecord,
    works: Record,
    entry: Reported,
    kind: KindOfFact,
    changes: Declared[KindOfChange],
) -> IntakeAnswer:
    """Runs the kind's rule, then stores the fact, then starts its work when the rule gives a kind.

    Can't tell is couldn't check, and stores nothing, so the fact sent again runs it all again. When
    the fact is stored and its work isn't started, the answer says so; sent again, it starts it.
    """
    try:
        change = kind_of_change(kind, entry.values, changes)
    except CantTellError as error:
        # Not swallowed: the answer is couldn't check, and its reason is the error's, which repeats
        # no value.
        return couldnt_check(f"its kind of fact's rule can't tell: {error}")
    if change is None:
        return _add(record, entry)
    first = _first(entry, change)
    if isinstance(first, IntakeAnswer):
        return first
    stored = _add(record, entry)
    if stored.taken is not Taken.STORED:
        return stored
    answer = _start(works, first)
    if answer.taken is Taken.STORED:
        return answer
    said = f"the fact is stored, and its work isn't started: {answer.reason}"
    return replace(answer, reason=said)


def _first(entry: Reported, change: KindOfChange) -> Happened | IntakeAnswer:
    """The work's first entry, or what the record would refuse of it."""
    try:
        first = Happened(
            work=facts_work(entry.member, entry.fact),
            stage=Stage.INTAKE,
            round=1,
            by=entry.by,
            at=entry.at,
            client=entry.member.client,
            member=entry.member.name,
            fact=entry.fact,
            kind=change.name,
        )
        refusal = refusal_of(first, WORK_KEYS)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the fact held.
        return couldnt_check(f"the fact's work couldn't be read whole: {type(error).__name__}")
    return first if refusal is None else refusal


def _add(record: MemberRecord, entry: Reported) -> IntakeAnswer:
    try:
        record.add(entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.A_CONFLICT)
    return STORED


def _start(works: Record, first: Happened) -> IntakeAnswer:
    """Finds the work the fact started, or starts it: one fact starts one work.

    No entry under its name: the first is added. The same first entry there: it adds nothing. Any
    other entry there is another work's. The read and the add are two acts, so a first step on the
    same name between them isn't caught here; the record's add refuses a different entry at the same
    key as a conflict.
    """
    try:
        kept = works.entries(first.work)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat the work's name.
        return couldnt_check(f"the work's record couldn't be read: {type(error).__name__}")
    if kept:
        return started(first.work) if kept[0] == first else refused(Refusal.ANOTHER_WORK)
    try:
        works.add(first)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_WORK)
    return started(first.work)
