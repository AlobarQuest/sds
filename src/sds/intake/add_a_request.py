"""Intake's "someone asked" door, reached through the "add a request" path (HQ decision D-105).

A request arrives with its own name, the text a person at the client typed, their signed login
token, and when it arrived. The token is checked first, then the request (rule 30), and then one
entry is added: a `Requested`, which starts the work named from the request's own name. Who asked
is the person the token checker names, and nothing that arrives says otherwise (rule 11). The text
is stored as typed, as data, and the request approves nothing.

The same request sent again is stored again and adds nothing; a different text or person under a
stored name is refused as a conflict. No answer repeats the token or the text (rule 23).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    fits_a_text_column,
    has_a_zone,
    is_text,
    key_columns,
    refusal_of,
    refusal_of_adding,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Requested
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.record.table import ENTRIES

KEY_COLUMNS = key_columns(ENTRIES, "entries_by_key")
# The most a request's text holds, in bytes of UTF-8: about ten thousand words, more than a person
# types into a form. It holds what one request adds to the record, and what a model reads at
# Propose, to a size that's known.
REQUEST_TEXT_BYTES = 65_536


@dataclass(frozen=True)
class Request:
    """A request as it arrives. Nothing here is checked until the path checks it.

    `name` is the request's own name, which the caller gives; the work is named from it.
    """

    name: str
    text: str = field(repr=False)
    token: SecretValue = field(repr=False)
    at: datetime


class ChecksALogin(Protocol):
    """What the path needs of `sds.identity_and_secrets.login_tokens.LoginTokenChecker`."""

    def check(self, token: SecretValue, /) -> TokenAnswer: ...


class AddARequest(Protocol):
    def __call__(self, record: Record, checker: ChecksALogin, arrived: object, /) -> IntakeAnswer:
        """Store the request in the work's record, or say why not.

        Stored, refused with its refusal by name, or couldn't check with a reason; only stored adds
        an entry. `sds.intake.request_conformance` checks a path.
        """
        ...


def add_a_request(record: Record, checker: ChecksALogin, arrived: object) -> IntakeAnswer:
    """Meets `AddARequest`."""
    if type(arrived) is not Request:
        return refused(Refusal.NOT_A_REQUEST, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_A_REQUEST, "its login token isn't a secret's value")
    who = _who_asked(checker, token)
    if isinstance(who, IntakeAnswer):
        return who
    if wrong := _not_whole(arrived):
        return refused(Refusal.NOT_A_REQUEST, wrong)
    if _holds(token, arrived.name, arrived.text):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    try:
        entry = Requested(
            work=arrived.name, stage=Stage.INTAKE, round=1, by=who, at=arrived.at, text=arrived.text
        )
        refusal = refusal_of(entry, KEY_COLUMNS)
        if refusal is None:
            refusal = _text_refusal(arrived.text)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the request held.
        return couldnt_check(f"the request couldn't be read whole: {type(error).__name__}")
    if refusal is not None:
        return refusal
    try:
        record.add(entry)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_REQUEST)
    return STORED


def _who_asked(checker: ChecksALogin, token: SecretValue) -> Actor | IntakeAnswer:
    """The person the checker names, or the answer that names no one."""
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
        if actor.kind is ActorKind.PERSON_AT_THE_CLIENT:
            return actor
    if answer.answer is Checked.REFUSED and isinstance(refusal, LoginRefusal):
        return refused(Refusal.LOGIN_REFUSED, refusal.value)
    if answer.answer is Checked.COULDNT_CHECK and is_text(answer.reason):
        reason = scrub(answer.reason, [token])
        return couldnt_check(f"the login token couldn't be checked: {reason}")
    return couldnt_check("the login check's answer can't be read")


def _not_whole(arrived: Request) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    fields = (
        ("its name", is_text(arrived.name)),
        ("its text", is_text(arrived.text)),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )
    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")


def _holds(token: SecretValue, *texts: str) -> bool:
    return any(token.reveal() in text for text in texts)


def _text_refusal(text: str) -> IntakeAnswer | None:
    """The text is kept in the body, as JSON. It's held to what a text column keeps, so it can be
    shown and read anywhere, and to `REQUEST_TEXT_BYTES`."""
    if not fits_a_text_column(text):
        return refused(Refusal.CANT_BE_KEPT, "its text holds a character the record can't keep")
    if len(text.encode()) > REQUEST_TEXT_BYTES:
        return refused(Refusal.CANT_BE_KEPT, f"its text is over {REQUEST_TEXT_BYTES} bytes")
    return None
