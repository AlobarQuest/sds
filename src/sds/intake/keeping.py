"""What both of Intake's doors check about an entry before the record sees it, and how each reads
the record's refusal of one.

What the record would refuse is refused here first, by name (rule 30): a secret's shape, a zone or
text it can't keep, and key text longer than its index takes. No answer repeats what the entry held.

It also holds the login token check that every path a person reaches makes first: who the checker
names, when that's the kind of person the path expects, or the answer that names no one; and whether
a text holds the token.
"""

from datetime import datetime
from typing import Protocol

from sqlalchemy import Table, UniqueConstraint

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.intake.answers import IntakeAnswer, Refusal, couldnt_check, refused
from sds.orchestrator.actors import PEOPLE, Actor, ActorKind
from sds.orchestrator.entries import ConflictError, Entry, check_time
from sds.record.errors import CantBeKeptError, SecretInEntryError
from sds.record.member_entries import MemberEntry
from sds.record.rows import rows_for
from sds.record.secret_screen import screen
from sds.record.table import ENTRIES, MEMBER_ENTRIES

# An index refuses a row past about 2,700 bytes, so each text in a key is held to version 1's limit
# for a reference, and the key fits with room to spare.
KEY_TEXT_BYTES = 512
# The most a request's text holds, in bytes of UTF-8: about ten thousand words, more than a person
# types into a form. It holds what one request adds to the record, what the secret screen reads,
# and what a model reads at Propose, to a size that's known. The text is kept in the body as JSON,
# which escapes a control character in six bytes, so the body can be up to six times the cap.
REQUEST_TEXT_BYTES = 65_536


def key_columns(table: Table, key: str) -> frozenset[str]:
    """The columns of the table's unique key named `key`."""
    return frozenset(
        name
        for each in table.constraints
        if isinstance(each, UniqueConstraint) and each.name == key
        for name in each.columns.keys()
    )


# The columns of each table's key: a work's entries, and a member's.
WORK_KEYS = key_columns(ENTRIES, "entries_by_key")
MEMBER_KEYS = key_columns(MEMBER_ENTRIES, "member_entries_by_key")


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


def bytes_over(value: str, cap: int) -> bool:
    """A character is at least a byte, so a longer text is over without being encoded. Half a pair
    counts as its own bytes."""
    return len(value) > cap or len(value.encode(errors="surrogatepass")) > cap


def over_a_cap(*texts: tuple[str, object, int]) -> IntakeAnswer | None:
    """The refusal of the first `(what, value, cap)` whose value is over its cap in bytes, or None.

    A value that isn't a `str` is skipped: the path's field check names it.
    """
    for what, value, cap in texts:
        if type(value) is str and bytes_over(value, cap):
            return refused(Refusal.CANT_BE_KEPT, f"its {what} is over {cap} bytes")
    return None


def wrong_or_blank(*fields: tuple[str, bool]) -> str:
    """Names the first `(name, right)` that isn't right, and never its value. Empty: none is."""
    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")


def a_character_it_cant_keep(*texts: tuple[str, str]) -> IntakeAnswer | None:
    """The refusal of the first `(what, value)` whose value a text column can't hold, or None."""
    for what, value in texts:
        if not fits_a_text_column(value):
            return refused(
                Refusal.CANT_BE_KEPT, f"its {what} holds a character the record can't keep"
            )
    return None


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


class ChecksALogin(Protocol):
    """What the path needs of `sds.identity_and_secrets.login_tokens.LoginTokenChecker`."""

    def check(self, token: SecretValue, /) -> TokenAnswer: ...


def who_asked(
    checker: ChecksALogin, token: SecretValue, *, expects: ActorKind
) -> Actor | IntakeAnswer:
    """The person the checker names, when they're the kind `expects` names, or the answer that names
    no one. A checker that names another kind of person is couldn't check (D-128): the path can't
    tell whether the login was meant for it, so it's neither a refusal nor a pass."""
    if expects not in PEOPLE:
        raise ValueError(f"a path expects a person, not {expects!r}")
    try:
        answer = checker.check(token)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, naming the error's type only, since its
        # text can hold the token.
        return couldnt_check(f"the login token couldn't be checked: {type(error).__name__}")
    if type(answer) is not TokenAnswer:
        return couldnt_check(f"the login check gave a {type(answer).__name__}, not an answer")
    actor, refusal = answer.actor, answer.refusal
    if answer.answer is Checked.WHO_IT_IS and type(actor) is Actor:
        if actor.kind is expects:
            return actor
        return couldnt_check("the login check named someone this path doesn't accept")
    if answer.answer is Checked.REFUSED and isinstance(refusal, LoginRefusal):
        return refused(Refusal.LOGIN_REFUSED, refusal.value)
    if answer.answer is Checked.COULDNT_CHECK and is_text(answer.reason):
        reason = scrub(answer.reason, [token])
        return couldnt_check(f"the login token couldn't be checked: {reason}")
    return couldnt_check("the login check's answer can't be read")


def holds_the_token(token: SecretValue, *texts: str) -> bool:
    return any(token.reveal() in text for text in texts)
