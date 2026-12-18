"""The client's answer to an onboarding proposed: approve or refuse (HQ decisions D-106 and D-174;
rules 7, 11, 30, and 31). It arrives on `POST /answers` (`sds.instance.web.client_paths`), told
from an answer to a proposal version by its `member`.

An answer arrives with the member's name, the fingerprint the client saw, approve or refuse, an
optional reason, the client's signed login token, and when it arrived. The token is checked first,
as for any answer (D-106), then the answer's fields (rule 30), then the member's record is read,
and the fingerprint must be the onboarding proposed last for that member (rule 31). Then one entry
is added: an `OnboardingAnswered`, naming the person the token checker names (rule 11) and the
fingerprint of the stored proposal.

A proposal has one answer: the entry's name is its fingerprint, so the record refuses a second,
different one, and a refusal is final for that fingerprint. The read and the add are two acts, so
between them a new proposal or another answer can come in. The record refuses an answer to any but
the onboarding proposed last, inside the member's lock, and the path answers from what the record
holds after its add. The same answer sent again is stored, and adds nothing (rule 21).

No answer repeats the token, the reason, or the member's name as it arrived (rule 23).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    MEMBER_KEYS,
    REQUEST_TEXT_BYTES,
    ChecksALogin,
    a_character_it_cant_keep,
    has_a_zone,
    holds_the_token,
    is_text,
    over_a_cap,
    refusal_of,
    refusal_of_adding,
    who_asked,
    wrong_or_blank,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer, ConflictError
from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.onboarding_approval import answer_to, latest_proposed
from sds.record.onboarding_entries import OnboardingAnswered
from sds.record.onboardings import Onboardings


@dataclass(frozen=True, kw_only=True)
class OnboardingAnswerArrival:
    """An answer as it arrives. Nothing here is checked until the path checks it.

    `fingerprint` is the one the client saw. `reason` is None when the client gives none.
    """

    member: str
    fingerprint: Fingerprint
    answer: Answer
    token: SecretValue = field(repr=False)
    at: datetime
    reason: str | None = field(default=None, repr=False)


def add_an_onboarding_answer(
    onboardings: Onboardings, checker: ChecksALogin, arrived: object
) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. Only stored adds
    an entry."""
    checked = _checked(onboardings, checker, arrived)
    if isinstance(checked, IntakeAnswer):
        return checked
    entry = checked
    entries = _read(onboardings, entry.member)
    if isinstance(entries, IntakeAnswer):
        return entries
    answer = _answer_of(entries, entry)
    if answer is not None:
        return answer
    try:
        onboardings.add(entry)
    except ConflictError:
        # Not swallowed: another answer took this proposal first, and the record says which.
        return _after_adding(onboardings, entry)
    except RefusedOnboardingError:
        # Not swallowed: a new onboarding was proposed after the read, so this one's answer is
        # refused as the record refused it.
        return refused(Refusal.NOT_THE_ONBOARDING)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_ONBOARDING_ANSWER)
    return _after_adding(onboardings, entry)


def _checked(
    onboardings: Onboardings, checker: ChecksALogin, arrived: object
) -> OnboardingAnswered | IntakeAnswer:
    """The answer's entry, checked token first; or the answer that refuses it."""
    if type(arrived) is not OnboardingAnswerArrival:
        return refused(Refusal.NOT_AN_ANSWER, f"it's a {type(arrived).__name__}")
    token = arrived.token
    if type(token) is not SecretValue:
        return refused(Refusal.NOT_AN_ANSWER, "its login token isn't a secret's value")
    who = who_asked(checker, token, expects=ActorKind.PERSON_AT_THE_CLIENT)
    if isinstance(who, IntakeAnswer):
        return who
    over = over_a_cap(
        ("member", arrived.member, KEY_TEXT_BYTES),
        ("reason", arrived.reason, REQUEST_TEXT_BYTES),
    )
    if over is not None:
        return over
    if wrong := _not_whole(arrived):
        return refused(Refusal.NOT_AN_ANSWER, wrong)
    refusal = _texts_refusal(arrived, token)
    if refusal is not None:
        return refusal
    entry = _entry(onboardings.client, arrived, who)
    refusal = refusal_of(entry, MEMBER_KEYS)
    return entry if refusal is None else refusal


def _not_whole(arrived: OnboardingAnswerArrival) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    return wrong_or_blank(
        ("its member", is_text(arrived.member)),
        ("its fingerprint", type(arrived.fingerprint) is Fingerprint),
        ("its answer", type(arrived.answer) is Answer),
        ("its reason", arrived.reason is None or is_text(arrived.reason)),
        ("its time", type(arrived.at) is datetime and has_a_zone(arrived.at)),
    )


def _texts_refusal(arrived: OnboardingAnswerArrival, token: SecretValue) -> IntakeAnswer | None:
    """The member's and the reason's: a character the record can't keep, or the login token."""
    texts = {"member": arrived.member}
    if arrived.reason is not None:
        texts["reason"] = arrived.reason
    kept = a_character_it_cant_keep(*texts.items())
    if kept is not None:
        return kept
    if holds_the_token(token, *texts.values()):
        return refused(Refusal.A_SECRET, "it holds its own login token")
    return None


def _entry(client: str, arrived: OnboardingAnswerArrival, who: Actor) -> OnboardingAnswered:
    return OnboardingAnswered(
        member=MemberName(client=client, name=arrived.member),
        by=who,
        at=arrived.at,
        fingerprint=arrived.fingerprint,
        answer=arrived.answer,
        reason=arrived.reason,
    )


def _read(onboardings: Onboardings, member: MemberName) -> Sequence[MemberEntry] | IntakeAnswer:
    try:
        return tuple(onboardings.entries(member.name))
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text, which
        # can repeat the member's name or a row.
        return couldnt_check(f"the member's record couldn't be read: {type(error).__name__}")


def _answer_of(entries: Sequence[MemberEntry], entry: OnboardingAnswered) -> IntakeAnswer | None:
    """What the record holds makes of the answer. None: the onboarding proposed last is the one it
    answers, and it has no answer yet."""
    proposed = latest_proposed(entries)
    if proposed is None:
        return refused(Refusal.NO_ONBOARDING)
    if proposed.fingerprint != entry.fingerprint:
        return refused(Refusal.NOT_THE_ONBOARDING)
    kept = answer_to(entries, proposed)
    if kept is None:
        return None
    return STORED if kept == entry else refused(Refusal.ANOTHER_ONBOARDING_ANSWER)


def _after_adding(onboardings: Onboardings, entry: OnboardingAnswered) -> IntakeAnswer:
    """Stored only when the record holds this answer, to the onboarding proposed last."""
    entries = _read(onboardings, entry.member)
    if isinstance(entries, IntakeAnswer):
        return couldnt_check(f"after the answer was sent to the record, {entries.reason}")
    answer = _answer_of(entries, entry)
    if answer is None:
        return couldnt_check("the record doesn't hold the answer it was sent")
    return answer
