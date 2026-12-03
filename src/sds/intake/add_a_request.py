"""Intake's "someone asked" door, reached through the "add a request" path (HQ decision D-105).

A request arrives with its own name, the text a person at the client typed, the member it's about
(the member's own name), their signed login token, and when it arrived. The token is checked first,
then the request, then that the member is one of the client's (rule 30), and then one entry is
added: a `Requested`, which starts the work named from the request's own name and names the member
as the client's portfolio holds it (HQ decision D-107). Who asked is the person the token checker
names, and nothing that arrives says otherwise (rule 11). The text is stored as typed, as data, and
the request approves nothing.

The same request sent again is stored again and adds nothing; a different text, person, or member
under a stored name is refused as a conflict, and so is a name that's already another work's. No
answer repeats the token or the text (rule 23), nor the member a refusal is about.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    fits_a_text_column,
    has_a_zone,
    is_text,
    key_columns,
    refusal_of,
    refusal_of_adding,
)
from sds.intake.members import CantReadMembers, members_in
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Requested
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.table import ENTRIES

KEY_COLUMNS = key_columns(ENTRIES, "entries_by_key")
# The most a request's text holds, in bytes of UTF-8: about ten thousand words, more than a person
# types into a form. It holds what one request adds to the record, what the secret screen reads,
# and what a model reads at Propose, to a size that's known. The text is kept in the body as JSON,
# which escapes a control character in six bytes, so the body can be up to six times the cap.
REQUEST_TEXT_BYTES = 65_536


@dataclass(frozen=True)
class Request:
    """A request as it arrives. Nothing here is checked until the path checks it.

    `name` is the request's own name, which the caller gives; the work is named from it. `member` is
    the member's own name, as the client names it.
    """

    name: str
    text: str = field(repr=False)
    member: str
    token: SecretValue = field(repr=False)
    at: datetime


class ChecksALogin(Protocol):
    """What the path needs of `sds.identity_and_secrets.login_tokens.LoginTokenChecker`."""

    def check(self, token: SecretValue, /) -> TokenAnswer: ...


class AddARequest(Protocol):
    def __call__(
        self, record: Record, checker: ChecksALogin, members: object, arrived: object, /
    ) -> IntakeAnswer:
        """Store the request in the work's record, or say why not.

        `members` is the client's members, as a `Portfolio`, or `Unread` with the reason. Stored,
        refused with its refusal by name, or couldn't check with a reason; only stored adds an
        entry. `sds.intake.request_conformance` checks a path.
        """
        ...


def add_a_request(
    record: Record, checker: ChecksALogin, members: object, arrived: object
) -> IntakeAnswer:
    """Meets `AddARequest`.

    A request refused for its token or for what it holds is refused before the members are read.
    """
    checked = _checked(checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    request, who = checked
    try:
        listed = members_in(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is couldn't check, and its reason is the error's.
        return couldnt_check(str(error))
    member = next((each for each in listed if each.name == request.member), None)
    if member is None:
        return refused(Refusal.NOT_A_MEMBER)
    # The member and its client's name come from the portfolio, never from what arrived.
    entry = _entry(request, who, member)
    if isinstance(entry, IntakeAnswer):
        return entry
    return _store(record, entry)


def _checked(checker: ChecksALogin, arrived: object) -> tuple[Request, Actor] | IntakeAnswer:
    """The request and who asked, checked token first; or the answer that refuses it."""
    if type(arrived) is not Request:
        return refused(Refusal.NOT_A_REQUEST, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_A_REQUEST, "its login token isn't a secret's value")
    who = _who_asked(checker, token)
    if isinstance(who, IntakeAnswer):
        return who
    over = _over_a_cap(arrived)
    if over is not None:
        return over
    if wrong := _not_whole(arrived):
        return refused(Refusal.NOT_A_REQUEST, wrong)
    if _holds(token, arrived.name, arrived.text, arrived.member):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    # Screened as it arrived. No client arrives, so the member's own name stands in for its
    # client's; this entry is never stored.
    as_it_arrived = MemberName(client=arrived.member, name=arrived.member)
    screened = _entry(arrived, who, as_it_arrived)
    if isinstance(screened, IntakeAnswer):
        return screened
    for what, value in (("text", arrived.text), ("member", arrived.member)):
        if not fits_a_text_column(value):
            return refused(
                Refusal.CANT_BE_KEPT, f"its {what} holds a character the record can't keep"
            )
    return arrived, who


def _entry(request: Request, who: Actor, member: MemberName) -> Requested | IntakeAnswer:
    """The request's entry, naming `member`, or what the record would refuse of it."""
    try:
        entry = Requested(
            work=request.name,
            stage=Stage.INTAKE,
            round=1,
            by=who,
            at=request.at,
            text=request.text,
            client=member.client,
            member=member.name,
        )
        refusal = refusal_of(entry, KEY_COLUMNS)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the request held.
        return couldnt_check(f"the request couldn't be read whole: {type(error).__name__}")
    return entry if refusal is None else refusal


def _store(record: Record, entry: Requested) -> IntakeAnswer:
    """Adds the request, unless its name is already another work's that no request started.

    The read and the add are two acts, so a first step on the same name between them isn't caught.
    """
    try:
        kept = record.entries(entry.work)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat the work's name.
        return couldnt_check(f"the record couldn't be read: {type(error).__name__}")
    if kept and not any(type(each) is Requested for each in kept):
        return refused(Refusal.ANOTHER_WORK)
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
        ("its member", is_text(arrived.member)),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )
    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")


def _holds(token: SecretValue, *texts: str) -> bool:
    return any(token.reveal() in text for text in texts)


def _over_a_cap(arrived: Request) -> IntakeAnswer | None:
    """Checked before anything else reads the name, the text, or the member whole. The member's name
    is held to a key text's cap, as a member's name is in a member's record."""
    for what, value, cap in (
        ("name", arrived.name, KEY_TEXT_BYTES),
        ("text", arrived.text, REQUEST_TEXT_BYTES),
        ("member", arrived.member, KEY_TEXT_BYTES),
    ):
        if type(value) is str and _bytes_over(value, cap):
            return refused(Refusal.CANT_BE_KEPT, f"its {what} is over {cap} bytes")
    return None


def _bytes_over(value: str, cap: int) -> bool:
    """A character is at least a byte, so a longer text is over without being encoded. Half a pair
    counts as its own bytes."""
    return len(value) > cap or len(value.encode(errors="surrogatepass")) > cap
