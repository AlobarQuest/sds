"""Change Manager's caller: the one part that calls its instance, to read the record and to add an
answer (HQ decisions D-105 and D-129).

Each call goes through the outbound guard (`sds.identity_and_secrets.outbound`), the estate's one
way out, to the instance's address, which the caller is given with the guard. Its permit allows a
`GET` of `RECORD` and a `POST` of `ANSWERS` there, and nothing else (rule 25). Every call sends
two secrets, and each goes only in its own header (rule 23): the signed-in person's login token
as the guard's credential, sent as `Authorization: Bearer`, and Change Manager's credential, good
only at its own instance, as the second secret under `CREDENTIAL_HEADER`. Neither is logged, put
in a body, or held by an answer the caller gives back; every reason is scrubbed of both.

Every reply is one of three answers (build quality 2), using Intake's `Taken` and `Refusal`:

- 200: stored, for an answer whose reply is exactly `{taken: stored}`; the works, for a read whose
  reply is in its closed form (`sds.change_manager.reading`, rule 30).
- 400 that's exactly `{taken: refused, refusal: <a Refusal member's name>}`: refused, naming it.
- 403: couldn't check, naming Change Manager's credential, which the instance refused. It's never
  refused: the person did nothing wrong.
- Anything else couldn't check: a 503, another status or body, a body that isn't JSON, or the
  guard's refusal or `NoAnswer`, named by the error's type. A read's reply that holds either
  secret couldn't check too, before it's read, so no work given back holds one.

An answer is sent once. With no reply it's couldn't check, and the caller never sends it again:
the person is told the answer wasn't recorded. A read is a `GET`, which the guard may try again.
"""

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, NoReturn

import structlog

from sds.change_manager.reading import NotItsForm, Place, UnreadWork, Version, Work, works_of
from sds.identity_and_secrets.outbound import (
    HeaderSecret,
    NoAnswer,
    Outbound,
    Permit,
    Refused,
    Reply,
    seconds,
)
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.instance.web.wire import (
    ANSWER,
    ANSWERS,
    APPROVE,
    CREDENTIAL_HEADER,
    CREDENTIAL_REFUSED,
    FINGERPRINT,
    FINGERPRINT_PREFIX,
    NUMBER,
    REASON,
    RECORD,
    REFUSAL,
    REFUSE,
    STATUSES,
    TAKEN,
    WORK,
)
from sds.intake.answers import STORED, IntakeAnswer, Refusal, Taken, couldnt_check, refused

__all__ = ["Caller", "Choice", "Place", "ReadAnswer", "UnreadWork", "Version", "Work", "permit_for"]

ALLOWED: Final = frozenset({("GET", RECORD), ("POST", ANSWERS)})
TIMEOUT: Final = 10.0
USER_AGENT: Final = "sds-change-manager-caller/1"
CREDENTIAL_REFUSED_REASON: Final = "the instance refused Change Manager's credential"
HOLDS_A_SECRET: Final = "the read's reply holds a secret the caller sent"

LOG = structlog.get_logger(__name__)


class Choice(Enum):
    """The person's answer to a proposal version."""

    APPROVE = APPROVE
    REFUSE = REFUSE


@dataclass(frozen=True)
class ReadAnswer:
    """Stored gives the works and the unread ones; refused names its refusal; refused and couldn't
    check give a reason, and no works."""

    taken: Taken
    works: tuple[Work, ...] = ()
    unread: tuple[UnreadWork, ...] = ()
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        answer = IntakeAnswer(self.taken, self.refusal, self.reason)
        if answer.taken is not Taken.STORED and (self.works or self.unread):
            raise ValueError("only stored gives works")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `taken` with `is`")


def permit_for(host: str) -> Permit:
    """Allows a `GET` of the record and a `POST` of an answer at `host`, and nothing else."""

    def permit(method: str, asked_host: str, path: str) -> bool:
        return asked_host == host and (method, path) in ALLOWED

    return permit


class Caller:
    """Calls the instance at `host` through `outbound`, with Change Manager's `credential`."""

    def __init__(
        self, host: str, outbound: Outbound, credential: SecretValue, *, timeout: float = TIMEOUT
    ) -> None:
        if type(outbound) is not Outbound:
            raise ValueError("the caller sends only through the outbound guard")
        if type(credential) is not SecretValue:
            raise ValueError("Change Manager's credential is a secret's value")
        self._host = host
        self._outbound = outbound
        self._credential = credential
        self._timeout = seconds(timeout)
        self._permit = permit_for(host)

    def __repr__(self) -> str:
        return f"Caller(host={self._host!r})"

    def read(self, token: SecretValue) -> ReadAnswer:
        """The person's works, as the record holds them, read with their login token."""
        _check_token(token)
        given = self._send("GET", RECORD, token, None)
        if isinstance(given, IntakeAnswer):
            return self._logged(RECORD, None, _read_answer(given))
        if given.status != STATUSES[Taken.STORED]:
            return self._logged(RECORD, given.status, _read_answer(_not_stored(given)))
        held = [token, self._credential]
        if any(secret.reveal().encode(errors="surrogatepass") in given.body for secret in held):
            answer = ReadAnswer(Taken.COULDNT_CHECK, reason=HOLDS_A_SECRET)
            return self._logged(RECORD, given.status, answer)
        try:
            works, unread = works_of(_object_from(given.body))
        except NotItsForm as error:
            # Not swallowed: a reply not in its form couldn't check, naming where, never a value.
            reason = scrub(f"the read's reply: {error}", held)
            return self._logged(
                RECORD, given.status, ReadAnswer(Taken.COULDNT_CHECK, reason=reason)
            )
        except RecursionError:
            # Not swallowed: a reply nested too deep to read couldn't check.
            answer = ReadAnswer(Taken.COULDNT_CHECK, reason="the read's reply is nested too deep")
            return self._logged(RECORD, given.status, answer)
        return self._logged(RECORD, given.status, ReadAnswer(Taken.STORED, works, unread))

    def answer(
        self, token: SecretValue, version: Version, choice: Choice, reason: str | None = None
    ) -> IntakeAnswer:
        """The person's answer to `version`, which the read gave: stored, refused, or couldn't
        check. It's sent once."""
        _check_token(token)
        if type(version) is not Version:
            raise ValueError("an answer is to a version the read gave")
        if type(choice) is not Choice:
            raise ValueError("an answer's choice is a `Choice`")
        if reason is not None and type(reason) is not str:
            raise ValueError("an answer's reason is text, or none")
        body = {
            WORK: version.work,
            NUMBER: version.number,
            FINGERPRINT: FINGERPRINT_PREFIX + version.fingerprint.sha256,
            ANSWER: choice.value,
            REASON: reason,
        }
        given = self._send("POST", ANSWERS, token, json.dumps(body, ensure_ascii=False).encode())
        if isinstance(given, IntakeAnswer):
            return self._logged(ANSWERS, None, given)
        if given.status != STATUSES[Taken.STORED]:
            return self._logged(ANSWERS, given.status, _not_stored(given))
        if _object_from(given.body) != {TAKEN: Taken.STORED.value}:
            answer = couldnt_check("the instance's reply to an answer isn't stored")
            return self._logged(ANSWERS, given.status, answer)
        return self._logged(ANSWERS, given.status, STORED)

    def _send(
        self, method: str, path: str, token: SecretValue, body: bytes | None
    ) -> Reply | IntakeAnswer:
        """The instance's reply, or couldn't check naming the error's type, scrubbed of both
        secrets."""
        headers = {"User-Agent": USER_AGENT}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            return self._outbound.send(
                method,
                self._host,
                path,
                query=(),
                headers=headers,
                permit=self._permit,
                credential=token,
                body=body,
                timeout=self._timeout,
                header_secret=HeaderSecret(name=CREDENTIAL_HEADER, value=self._credential),
            )
        except (Refused, NoAnswer, ValueError) as error:
            # Not swallowed: the call couldn't be made or got no reply, which couldn't check,
            # named by the error's type alone, since its text can hold what was sent.
            reason = f"the instance couldn't be asked: {type(error).__name__}"
            return couldnt_check(scrub(reason, [token, self._credential]))

    def _logged[A: (IntakeAnswer, ReadAnswer)](self, path: str, status: int | None, answer: A) -> A:
        """One line naming the path, the status, and the answer: never a secret, a body, or a
        reason's text."""
        refusal = answer.refusal.name if answer.refusal is not None else None
        log = LOG.info if answer.taken is Taken.STORED else LOG.warning
        log(
            "change manager call",
            path=path,
            status=status,
            taken=answer.taken.value,
            refusal=refusal,
        )
        return answer


def _check_token(token: object) -> None:
    if type(token) is not SecretValue:
        raise ValueError("a person's login token is a secret's value")


def _not_stored(reply: Reply) -> IntakeAnswer:
    """The answer a reply other than 200 gives: refused only for a 400 that names a `Refusal`."""
    if reply.status == CREDENTIAL_REFUSED:
        return couldnt_check(CREDENTIAL_REFUSED_REASON)
    if reply.status == STATUSES[Taken.REFUSED]:
        given = _object_from(reply.body)
        if (
            given is not None
            and given.keys() == {TAKEN, REFUSAL}
            and given[TAKEN] == Taken.REFUSED.value
            and type(given[REFUSAL]) is str
            and given[REFUSAL] in Refusal.__members__
        ):
            return refused(Refusal[given[REFUSAL]])
    if reply.status == STATUSES[Taken.COULDNT_CHECK] and _object_from(reply.body) == {
        TAKEN: Taken.COULDNT_CHECK.value
    }:
        return couldnt_check("the instance couldn't check")
    return couldnt_check(f"the instance's reply isn't one of its answers: status {reply.status}")


def _read_answer(answer: IntakeAnswer) -> ReadAnswer:
    return ReadAnswer(answer.taken, refusal=answer.refusal, reason=answer.reason)


def _object_from(body: bytes) -> dict[str, Any] | None:
    """The body's one JSON object, naming each key once; otherwise None."""
    try:
        given = json.loads(body, object_pairs_hook=_once_each, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't one JSON object is no object, which couldn't check.
        return None
    return given if type(given) is dict else None


def _once_each(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    given = dict(pairs)
    if len(given) != len(pairs):
        raise ValueError("a JSON object names a key twice")
    return given


def _refuse_constant(constant: str) -> NoReturn:
    raise ValueError(f"{constant} isn't JSON")
