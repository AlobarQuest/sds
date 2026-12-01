"""What both of Intake's doors check about an entry before the record sees it, and how each reads
the record's refusal of one.

What the record would refuse is refused here first, by name (rule 30): a secret's shape, a zone or
text it can't keep, and key text longer than its index takes. No answer repeats what the entry held.
"""

from datetime import datetime

from sqlalchemy import Table, UniqueConstraint

from sds.intake.answers import IntakeAnswer, Refusal, couldnt_check, refused
from sds.orchestrator.entries import ConflictError, Entry, check_time
from sds.record.errors import CantBeKeptError, SecretInEntryError
from sds.record.member_entries import MemberEntry
from sds.record.rows import rows_for
from sds.record.secret_screen import screen

# An index refuses a row past about 2,700 bytes, so each text in a key is held to version 1's limit
# for a reference, and the key fits with room to spare.
KEY_TEXT_BYTES = 512


def key_columns(table: Table, key: str) -> frozenset[str]:
    """The columns of the table's unique key named `key`."""
    return frozenset(
        name
        for each in table.constraints
        if isinstance(each, UniqueConstraint) and each.name == key
        for name in each.columns.keys()
    )


def is_text(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def has_a_zone(at: datetime) -> bool:
    try:
        check_time(at)
    except Exception:
        # A zone that can't give its offset, whatever it raises, isn't a zone. Nothing is lost:
        # the answer is refused, and names the time.
        return False
    return True


def fits_a_text_column(value: str) -> bool:
    """A text column can't hold a NUL, nor half of a pair."""
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return "\x00" not in value


def refusal_of(entry: Entry | MemberEntry, keys: frozenset[str]) -> IntakeAnswer | None:
    """What the record would refuse: a secret's shape, a zone it can't keep, or text it can't.

    `keys` are the columns of the entry's table that its key is made of. The record's own screen
    says which, so its list of secret shapes stays the one list. The body is JSON, which escapes
    what a text column can't hold, so its texts aren't checked here.
    """
    try:
        screen(entry)
    except SecretInEntryError as error:
        # The screen's message names the shapes' kinds and nothing the entry holds.
        return refused(Refusal.A_SECRET, str(error))
    except CantBeKeptError:
        return refused(Refusal.CANT_BE_KEPT, "its time's zone, or what it holds")
    for column, value in rows_for(entry).row_of(entry).items():
        if column == "body" or type(value) is not str:
            continue
        if not fits_a_text_column(value):
            return refused(Refusal.CANT_BE_KEPT, f"its {column} holds a character a column can't")
        if column in keys and len(value.encode()) > KEY_TEXT_BYTES:
            return refused(Refusal.CANT_BE_KEPT, f"its {column} is over {KEY_TEXT_BYTES} bytes")
    return None


def refusal_of_adding(error: Exception, conflict: Refusal) -> IntakeAnswer:
    """The answer to the record's error on adding an entry. `conflict` is the door's own refusal
    for another entry under the same name."""
    if isinstance(error, ConflictError):
        return refused(conflict)
    if isinstance(error, SecretInEntryError):
        return refused(Refusal.A_SECRET)
    if isinstance(error, CantBeKeptError):
        return refused(Refusal.CANT_BE_KEPT)
    # Not swallowed: the answer is couldn't check, and it names the error. Not its text, which can
    # repeat what the entry held.
    return couldnt_check(f"the record didn't take it: {type(error).__name__}")
