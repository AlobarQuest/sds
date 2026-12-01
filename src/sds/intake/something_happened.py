"""Intake's "something happened" door: a reported fact, checked, is stored in the member's record.

It stores the fact and decides nothing else (HQ decision D-102). What arrives is checked before the
record sees it (rule 30): each field is the type it claims and isn't blank, the time has a zone, and
what the record would refuse is refused here first, by name. No answer repeats what the fact held.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy import UniqueConstraint

from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Member, Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import ConflictError, check_time
from sds.record.errors import CantBeKeptError, SecretInEntryError
from sds.record.member_entries import MemberName, Reported
from sds.record.member_record import MemberRecord
from sds.record.rows import MEMBER_ROWS
from sds.record.secret_screen import screen
from sds.record.table import MEMBER_ENTRIES


@dataclass(frozen=True)
class ReportedFact:
    """A fact as it arrives. Nothing here is checked until the door checks it.

    `fact` is the fact's own name, such as "backup 2026-01-01"; `happened` says what happened.
    """

    member: MemberName
    fact: str
    happened: str
    by: Actor
    at: datetime


# The record's key for an entry about a member. Its index refuses a row past about 2,700 bytes, so
# each text in it is held to version 1's limit for a reference, and the key fits with room to spare.
KEY_COLUMNS = frozenset(
    name
    for each in MEMBER_ENTRIES.constraints
    if isinstance(each, UniqueConstraint) and each.name == "member_entries_by_key"
    for name in each.columns.keys()
)
KEY_TEXT_BYTES = 512


class SomethingHappened(Protocol):
    def __call__(self, record: MemberRecord, members: object, reported: object, /) -> IntakeAnswer:
        """Store the fact in the record, or say why not.

        `members` is the client's members, as a `Portfolio`, or `Unread` with the reason. A fact
        sent again is stored again and adds nothing. `sds.intake.conformance` checks a door.
        """
        ...


def something_happened(record: MemberRecord, members: object, reported: object) -> IntakeAnswer:
    """Meets `SomethingHappened`.

    A fact refused for what it holds is refused whatever the members' list says.
    """
    if type(reported) is not ReportedFact:
        return refused(Refusal.NOT_WHOLE, f"it's a {type(reported).__name__}")
    if wrong := _not_whole(reported):
        return refused(Refusal.NOT_WHOLE, wrong)
    try:
        entry = Reported(
            member=reported.member,
            fact=reported.fact,
            happened=reported.happened,
            by=reported.by,
            at=reported.at,
        )
        refusal = _refusal_of(entry)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the fact held.
        return couldnt_check(f"the fact couldn't be read whole: {type(error).__name__}")
    if refusal is not None:
        return refusal
    try:
        listed = _members_in(members)
    except _CantRead as error:
        # Not swallowed: the answer is couldn't check, and its reason is the error's.
        return couldnt_check(str(error))
    if entry.member not in listed:
        return refused(Refusal.NOT_A_MEMBER)
    return _add(record, entry)


def _not_whole(reported: ReportedFact) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    member, by = reported.member, reported.by
    fields = (
        ("its member", type(member) is MemberName and _names(member, "client", "name")),
        ("its name", _is_text(reported.fact)),
        ("what happened", _is_text(reported.happened)),
        ("its actor", type(by) is Actor and type(by.kind) is ActorKind and _names(by, "name")),
        ("its time", type(reported.at) is datetime and _has_a_zone(reported.at)),
    )
    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")


def _names(holder: object, *names: str) -> bool:
    return all(_is_text(getattr(holder, name, None)) for name in names)


def _is_text(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def _has_a_zone(at: datetime) -> bool:
    try:
        check_time(at)
    except Exception:
        # A zone that can't give its offset, whatever it raises, isn't a zone. Nothing is lost:
        # the answer is refused, and names the time.
        return False
    return True


def _refusal_of(entry: Reported) -> IntakeAnswer | None:
    """What the record would refuse: a secret's shape, a zone it can't keep, or text it can't.

    The record's own screen says which, so its list of secret shapes stays the one list.
    """
    try:
        screen(entry)
    except SecretInEntryError as error:
        # The screen's message names the shapes' kinds and nothing the entry holds.
        return refused(Refusal.A_SECRET, str(error))
    except CantBeKeptError:
        return refused(Refusal.CANT_BE_KEPT, "its time's zone, or what it holds")
    for column, value in MEMBER_ROWS.row_of(entry).items():
        # A text column can't hold a NUL, nor half of a pair; the body is JSON, which escapes them.
        if column == "body" or type(value) is not str:
            continue
        if not _fits_a_text_column(value):
            return refused(Refusal.CANT_BE_KEPT, f"its {column} holds a character a column can't")
        if column in KEY_COLUMNS and len(value.encode()) > KEY_TEXT_BYTES:
            return refused(Refusal.CANT_BE_KEPT, f"its {column} is over {KEY_TEXT_BYTES} bytes")
    return None


def _fits_a_text_column(value: str) -> bool:
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return "\x00" not in value


class _CantRead(Exception):
    """The client's members aren't read whole. The message is the reason, and holds no secret."""


def _members_in(members: object) -> frozenset[MemberName]:
    if isinstance(members, Unread):
        raise _CantRead(f"the client's members can't be read: {members.reason}")
    if type(members) is not Portfolio:
        raise _CantRead(f"the client's members are a {type(members).__name__}, not a portfolio")
    listed = getattr(members, "members", None)
    if type(listed) is not frozenset or not all(type(each) is Member for each in listed):
        raise _CantRead("the client's members hold something that isn't a member")
    return frozenset(MemberName.of(each) for each in listed)


def _add(record: MemberRecord, entry: Reported) -> IntakeAnswer:
    try:
        record.add(entry)
    except ConflictError:
        return refused(Refusal.A_CONFLICT)
    except SecretInEntryError:
        return refused(Refusal.A_SECRET)
    except CantBeKeptError:
        return refused(Refusal.CANT_BE_KEPT)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the fact held.
        return couldnt_check(f"the record didn't take it: {type(error).__name__}")
    return STORED
