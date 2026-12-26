"""Change Manager's caller: the one part that calls its instance, to read a page of the works, one
work, one onboarding, or what's in force for each member, for the client or for the Warden's view,
to add an answer to a proposal version or to an onboarding proposed, to add the client's acceptance
of a round, or that they don't accept it, to add the client's change to a directive or a version
limit, to add the client's mark that an exposed credential is rotated, to act on a work: the
client's cancel, and the Warden's close, retry, and lift, and to add the Warden's switch of a house
rule for a member (HQ decisions D-105, D-109, D-128, D-129, D-132, and D-174).

Each call goes through the outbound guard (`sds.identity_and_secrets.outbound`), the estate's one
way out, to the instance's address, which the caller is given with the guard. Its permit allows a
`GET` of each of the client's and the Warden's reads (`CLIENTS_READS`, `WARDENS_READS`) and a `POST`
of `ANSWERS`, of each act's own path there (`ACT_PATHS`), and of the switch's (`SWITCHES`), and
nothing else (rule 25): an answer, an onboarding's answer, an acceptance, a change to a directive or
a version limit, and a mark all go to `ANSWERS`, told apart by their fields. The instance takes the
cancel only with the client's login token, and the Warden's three and the switch only with the
Warden's. Each read is told whose paths it's at, so the Warden's reads are the client's at the
Warden's paths, with the Warden's login token: their replies have the same closed forms, but for
each member's house rules, and are judged the same way. A work's name goes only in the query of the
read of that work, and is logged nowhere. Every call sends two secrets, and each goes only in its
own header (rule 23): the signed-in person's login token as the guard's credential, sent as
`Authorization: Bearer`, and Change Manager's credential, good only at its own instance, as the
second secret under `CREDENTIAL_HEADER`. Neither is logged, put in a body, or held by an answer the
caller gives back; every reason is scrubbed of both.

The caller holds where Change Manager's credential is placed (D-168), never the credential: each
read, answer, and acceptance reads the placed source once, before anything is sent, and uses that
value for the call alone, so a credential rotated in place is the one the next call sends. A source
that's not there, couldn't check, raises, or gives what isn't an answer is couldn't check, naming
Change Manager's credential and never its value, and nothing is sent.

Every reply is one of three answers (build quality 2), using Intake's `Taken` and `Refusal`:

- 200: stored, for an answer or an acceptance whose reply is exactly `{taken: stored}`; what was
  asked for, for a read whose reply is in its closed form (`sds.change_manager.reading` and
  `sds.change_manager.parts_reading`, rule 30).
- 400 that's exactly `{taken: refused, refusal: <a Refusal member's name>}`: refused, naming it.
- 403: couldn't check, naming Change Manager's credential, which the instance refused. It's never
  refused: the person did nothing wrong.
- Anything else couldn't check: a 503, another status or body, a body that isn't JSON, or the
  guard's refusal or `NoAnswer`, named by the error's type. A read's reply that holds either
  secret couldn't check too, before it's read, so no work given back holds one.

An answer, an onboarding's answer, an acceptance, a change, or an act is sent once. With no reply
it's couldn't check, and the caller never sends it again: the person is told so. A read is a `GET`,
which the guard may try again.

`check_credential` is the check, for a rotation (rule 16) and for the instance's lane that puts a
credential back, that the instance takes Change Manager's credential as it's placed now: one read of
`RECORD` with the credential and no login token. The instance checks the credential before the
login, so a 400 that's exactly the login refused is passed; a 401 or 403 is failed, and so is a
credential that isn't there, as in a new container, with nothing sent; anything else, or no reply,
or a credential that's there but couldn't be read, is couldn't check. It opens nothing else, and its
answer is one of the three, holding no value.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Final, NoReturn

import structlog

from sds.change_manager.parts_reading import MemberParts, members_parts_of, wardens_parts_of
from sds.change_manager.reading import (
    Exposure,
    NotItsForm,
    Onboarding,
    Page,
    Place,
    UnreadWork,
    Version,
    Work,
    one_onboarding_of,
    one_work_of,
    page_of,
)
from sds.checks.json_object import object_from as _object_from
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import (
    HeaderSecret,
    NoAnswer,
    Outbound,
    Permit,
    Refused,
    Reply,
    seconds,
)
from sds.identity_and_secrets.placed_file import PlacedCredential, placed_answer, read_placed
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.instance.web.wire import (
    ACCEPT,
    ANSWER,
    ANSWERS,
    APPROVE,
    BELOW,
    CANCEL,
    CANCELS,
    CHANGES,
    CLIENTS_READS,
    CLOSE,
    CLOSES,
    CREDENTIAL_HEADER,
    CREDENTIAL_REFUSED,
    DIRECTIVE,
    EXPOSURE,
    FINGERPRINT,
    FINGERPRINT_PREFIX,
    HOUSE_RULE,
    LIFT,
    LIFTS,
    MEMBER,
    NOT_ACCEPT,
    NUMBER,
    ON,
    PAGE,
    REASON,
    RECORD,
    REFUSAL,
    REFUSE,
    REMOVE,
    RETRIES,
    RETRY,
    ROTATED,
    ROUND,
    SET,
    STATUSES,
    SWITCHES,
    TAKEN,
    VERSION_LIMIT,
    WARDENS_READS,
    WORK,
    ReadPaths,
)
from sds.intake.answers import STORED, IntakeAnswer, Refusal, Taken, couldnt_check, refused

__all__ = [
    "Acceptance",
    "Caller",
    "Choice",
    "Exposure",
    "HouseRuleSwitch",
    "Onboarding",
    "Page",
    "PartChange",
    "Place",
    "ReadAnswer",
    "UnreadWork",
    "Version",
    "Work",
    "permit_for",
]

# Each act's path, by its name.
ACT_PATHS: Final = MappingProxyType({CANCEL: CANCELS, CLOSE: CLOSES, RETRY: RETRIES, LIFT: LIFTS})
# The acts that name the round the person saw.
NAMES_ITS_ROUND: Final = frozenset({RETRY, LIFT})
ALLOWED: Final = frozenset(
    {
        ("POST", ANSWERS),
        ("POST", SWITCHES),
        *(("POST", path) for path in ACT_PATHS.values()),
        *(
            ("GET", path)
            for reads in (CLIENTS_READS, WARDENS_READS)
            for path in (reads.page, reads.work, reads.onboarding, reads.parts)
        ),
    }
)
TIMEOUT: Final = 10.0
USER_AGENT: Final = "sds-change-manager-caller/1"
CREDENTIAL_REFUSED_REASON: Final = "the instance refused Change Manager's credential"
# The statuses a credential check reads as the instance refusing the credential.
REFUSES_THE_CREDENTIAL: Final = frozenset({401, CREDENTIAL_REFUSED})
HOLDS_A_SECRET: Final = "the read's reply holds a secret the caller sent"
# Read with no shape check: the credential's shape is declared by the piece that makes it.
CREDENTIAL: Final = "Change Manager's credential"

LOG = structlog.get_logger(__name__)


class Choice(Enum):
    """The person's answer to a proposal version."""

    APPROVE = APPROVE
    REFUSE = REFUSE


class Acceptance(Enum):
    """The person's answer to a round of work they asked for."""

    ACCEPT = ACCEPT
    NOT_ACCEPT = NOT_ACCEPT


@dataclass(frozen=True, kw_only=True)
class PartChange:
    """The person's change to one of a member's parts: `part` is `wire.DIRECTIVE` or
    `wire.VERSION_LIMIT`, and `name` the kind of change or the dependency. It's set or removed.
    `below` is the version to stay below for a limit that's set, or None. `changes` is how many
    changes the page showed that it had had."""

    member: str
    part: str
    name: str = field(repr=False)
    sets: bool
    below: str | None = field(repr=False)
    changes: int

    def __post_init__(self) -> None:
        if self.part not in (DIRECTIVE, VERSION_LIMIT):
            raise ValueError("a change is to a directive or a version limit")


@dataclass(frozen=True, kw_only=True)
class HouseRuleSwitch:
    """The Warden's switch of a house rule, by its number, for a member, on or off, with the reason.
    `changes` is how many switches the page showed that it had had."""

    member: str
    house_rule: int
    on: bool
    reason: str = field(repr=False)
    changes: int


@dataclass(frozen=True)
class ReadAnswer[T]:
    """Stored gives what was asked for, `given`; refused names its refusal; refused and couldn't
    check give a reason, and nothing read."""

    taken: Taken
    given: T | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        answer = IntakeAnswer(self.taken, self.refusal, self.reason)
        if (answer.taken is Taken.STORED) is (self.given is None):
            raise ValueError("stored gives what was read, and nothing else does")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `taken` with `is`")


def permit_for(host: str) -> Permit:
    """Allows a `GET` of each of the client's and the Warden's reads, and a `POST` of an answer,
    of each act on a work, and of the switch of a house rule, at `host`, and nothing else."""

    def permit(method: str, asked_host: str, path: str) -> bool:
        return asked_host == host and (method, path) in ALLOWED

    return permit


class Caller:
    """Calls the instance at `host` through `outbound`, with Change Manager's credential, read
    from where it's placed, `credential`, at each call."""

    def __init__(
        self,
        host: str,
        outbound: Outbound,
        credential: PlacedCredential,
        *,
        timeout: float = TIMEOUT,
    ) -> None:
        if type(outbound) is not Outbound:
            raise ValueError("the caller sends only through the outbound guard")
        if not callable(getattr(credential, "read", None)):
            raise ValueError("Change Manager's credential is given as where it's placed, a source")
        self._host = host
        self._outbound = outbound
        self._credential = credential
        self._timeout = seconds(timeout)
        self._permit = permit_for(host)

    def __repr__(self) -> str:
        return f"Caller(host={self._host!r})"

    def read_page(self, reads: ReadPaths, token: SecretValue, number: int) -> ReadAnswer[Page]:
        """Page `number` of the client's works, read with the login token of the person whose
        `reads` they are."""
        query = (PAGE, str(number))
        return self._read(reads.page, query, token, lambda reply: page_of(reply, number))

    def read_work(
        self, reads: ReadPaths, token: SecretValue, work: str
    ) -> ReadAnswer[Work | UnreadWork | Exposure]:
        """The work named `work` alone, that it couldn't be read, or the exposed credential by that
        name."""
        return self._read(reads.work, (WORK, work), token, lambda reply: one_work_of(reply, work))

    def read_onboarding(
        self, reads: ReadPaths, token: SecretValue, member: str
    ) -> ReadAnswer[Onboarding]:
        """The onboarding proposed last for `member` alone."""
        query = (MEMBER, member)
        return self._read(
            reads.onboarding, query, token, lambda reply: one_onboarding_of(reply, member)
        )

    def read_parts(
        self, reads: ReadPaths, token: SecretValue
    ) -> ReadAnswer[tuple[MemberParts, ...]]:
        """What's in force for each onboarded member: its directives, its version limits, and its
        switched-off house rules, or, for the Warden, each house rule that can be switched."""
        form = wardens_parts_of if reads == WARDENS_READS else members_parts_of
        return self._read(reads.parts, None, token, form)

    def _read[T](
        self,
        path: str,
        query: tuple[str, str] | None,
        token: SecretValue,
        form: Callable[[object], T],
    ) -> ReadAnswer[T]:
        """What the read at `path` gives for `query`, when it takes one, read with `token`, in its
        `form`."""
        _check_token(token)
        credential = read_placed(self._credential, CREDENTIAL)
        if isinstance(credential, str):
            return self._logged(path, None, _not_given(couldnt_check(credential)))
        asked = () if query is None else (query,)
        given = self._send("GET", path, token, credential, None, *asked)
        if isinstance(given, IntakeAnswer):
            return self._logged(path, None, _not_given(given))
        if given.status != STATUSES[Taken.STORED]:
            return self._logged(path, given.status, _not_given(_not_stored(given)))
        held = [token, credential]
        if any(secret.reveal().encode(errors="surrogatepass") in given.body for secret in held):
            return self._logged(path, given.status, _not_given(couldnt_check(HOLDS_A_SECRET)))
        try:
            read = form(_object_from(given.body))
        except NotItsForm as error:
            # Not swallowed: a reply not in its form couldn't check, naming where, never a value.
            reason = scrub(f"the read's reply: {error}", held)
            return self._logged(path, given.status, _not_given(couldnt_check(reason)))
        except RecursionError:
            # Not swallowed: a reply nested too deep to read couldn't check.
            answer = couldnt_check("the read's reply is nested too deep")
            return self._logged(path, given.status, _not_given(answer))
        return self._logged(path, given.status, ReadAnswer(Taken.STORED, read))

    def check_credential(self) -> Answer:
        """Whether the instance takes Change Manager's credential as it's placed now: passed,
        failed, or couldn't check. One that isn't placed is failed."""
        placed = placed_answer(self._credential, CREDENTIAL)
        if placed.answer is Read.NOT_THERE:
            return _checked(None, Answer.FAILED)
        if placed.value is None:
            return _checked(None, Answer.COULDNT_CHECK)
        given = self._send("GET", RECORD, None, placed.value, None)
        if isinstance(given, IntakeAnswer):
            return _checked(None, Answer.COULDNT_CHECK)
        if given.status in REFUSES_THE_CREDENTIAL:
            return _checked(given.status, Answer.FAILED)
        answer = _not_stored(given)
        if answer.taken is Taken.REFUSED and answer.refusal is Refusal.LOGIN_REFUSED:
            return _checked(given.status, Answer.PASSED)
        return _checked(given.status, Answer.COULDNT_CHECK)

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
        return self._posted(token, body)

    def answer_onboarding(
        self,
        token: SecretValue,
        onboarding: Onboarding,
        choice: Choice,
        reason: str | None = None,
    ) -> IntakeAnswer:
        """The person's answer to `onboarding`, which the read gave: stored, refused, or couldn't
        check. It's sent once."""
        _check_token(token)
        if type(onboarding) is not Onboarding:
            raise ValueError("an answer is to an onboarding the read gave")
        if type(choice) is not Choice:
            raise ValueError("an answer's choice is a `Choice`")
        if reason is not None and type(reason) is not str:
            raise ValueError("an answer's reason is text, or none")
        body = {
            MEMBER: onboarding.member,
            FINGERPRINT: FINGERPRINT_PREFIX + onboarding.fingerprint.sha256,
            ANSWER: choice.value,
            REASON: reason,
        }
        return self._posted(token, body)

    def change_part(self, token: SecretValue, change: PartChange) -> IntakeAnswer:
        """The person's change to a directive or a version limit: stored, refused, or couldn't
        check. It's sent once."""
        _check_token(token)
        if type(change) is not PartChange:
            raise ValueError("a change to a directive or a version limit is a `PartChange`")
        body: dict[str, object] = {
            MEMBER: change.member,
            change.part: change.name,
            ANSWER: SET if change.sets else REMOVE,
            CHANGES: change.changes,
        }
        if change.below is not None:
            body[BELOW] = change.below
        return self._posted(token, body)

    def mark_rotated(self, token: SecretValue, exposure: Exposure) -> IntakeAnswer:
        """The person's mark that `exposure`, which the read gave, is rotated: stored, refused, or
        couldn't check. It's sent once."""
        _check_token(token)
        if type(exposure) is not Exposure:
            raise ValueError("a mark is of an exposed credential the read gave")
        return self._posted(token, {EXPOSURE: exposure.work, ANSWER: ROTATED})

    def accept(
        self,
        token: SecretValue,
        work: Work,
        round: int,
        acceptance: Acceptance,
        reason: str | None = None,
    ) -> IntakeAnswer:
        """The person's acceptance of `work`'s `round`, or that they don't accept it, with a reason
        only then: stored, refused, or couldn't check. It's sent once."""
        _check_token(token)
        if type(work) is not Work:
            raise ValueError("an acceptance is of a work the read gave")
        if type(round) is not int or round < 1:
            raise ValueError("an acceptance's round is a whole number, at least 1")
        if type(acceptance) is not Acceptance:
            raise ValueError("an acceptance's answer is an `Acceptance`")
        if reason is not None and type(reason) is not str:
            raise ValueError("an acceptance's reason is text, or none")
        if reason is not None and acceptance is Acceptance.ACCEPT:
            raise ValueError("an acceptance's reason goes only with not accepting")
        body = {WORK: work.work, ROUND: round, ANSWER: acceptance.value, REASON: reason}
        return self._posted(token, body)

    def act(self, token: SecretValue, act: str, work: Work) -> IntakeAnswer:
        """The person's act on `work`, which the read gave, by its name in `wire.ACTS`: stored,
        refused, or couldn't check. A retry and a lift name the round where the read said the work
        stands. It's sent once."""
        _check_token(token)
        if type(work) is not Work or work.place is None:
            raise ValueError("an act is on a work the read gave, which stands at a stage")
        path = ACT_PATHS.get(act)
        if path is None:
            raise ValueError("an act is one of `wire.ACTS`")
        body: dict[str, object] = {WORK: work.work}
        if act in NAMES_ITS_ROUND:
            body[ROUND] = work.place.round
        return self._posted(token, body, path)

    def switch_house_rule(self, token: SecretValue, switch: HouseRuleSwitch) -> IntakeAnswer:
        """The Warden's switch of a house rule: stored, refused, or couldn't check. It's sent
        once."""
        _check_token(token)
        if type(switch) is not HouseRuleSwitch:
            raise ValueError("a switch of a house rule is a `HouseRuleSwitch`")
        body: dict[str, object] = {
            MEMBER: switch.member,
            HOUSE_RULE: switch.house_rule,
            ON: switch.on,
            REASON: switch.reason,
            CHANGES: switch.changes,
        }
        return self._posted(token, body, SWITCHES)

    def _posted(
        self, token: SecretValue, body: dict[str, object], path: str = ANSWERS
    ) -> IntakeAnswer:
        """`body` posted once to `path`: stored only for a 200 that's exactly stored."""
        credential = read_placed(self._credential, CREDENTIAL)
        if isinstance(credential, str):
            return self._logged(path, None, couldnt_check(credential))
        encoded = json.dumps(body, ensure_ascii=False).encode()
        given = self._send("POST", path, token, credential, encoded)
        if isinstance(given, IntakeAnswer):
            return self._logged(path, None, given)
        if given.status != STATUSES[Taken.STORED]:
            return self._logged(path, given.status, _not_stored(given))
        if _object_from(given.body) != {TAKEN: Taken.STORED.value}:
            answer = couldnt_check("the instance's reply isn't stored")
            return self._logged(path, given.status, answer)
        return self._logged(path, given.status, STORED)

    def _send(
        self,
        method: str,
        path: str,
        token: SecretValue | None,
        credential: SecretValue,
        body: bytes | None,
        *query: tuple[str, str],
    ) -> Reply | IntakeAnswer:
        """The instance's reply, or couldn't check naming the error's type, scrubbed of both
        secrets. With no `token`, no login is sent."""
        headers = {"User-Agent": USER_AGENT}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            return self._outbound.send(
                method,
                self._host,
                path,
                query=query,
                headers=headers,
                permit=self._permit,
                credential=token,
                body=body,
                timeout=self._timeout,
                header_secret=HeaderSecret(name=CREDENTIAL_HEADER, value=credential),
            )
        except (Refused, NoAnswer, ValueError) as error:
            # Not swallowed: the call couldn't be made or got no reply, which couldn't check,
            # named by the error's type alone, since its text can hold what was sent.
            reason = f"the instance couldn't be asked: {type(error).__name__}"
            held = [credential] if token is None else [token, credential]
            return couldnt_check(scrub(reason, held))

    def _logged[A: IntakeAnswer | ReadAnswer[Any]](
        self, path: str, status: int | None, answer: A
    ) -> A:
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


def _checked(status: int | None, answer: Answer) -> Answer:
    """One line naming the status and the credential check's answer: never a value."""
    log = LOG.info if answer is Answer.PASSED else LOG.warning
    log("change manager credential check", status=status, answer=answer.value)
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
        if given is not None and given.keys() == {TAKEN, REFUSAL}:
            refusal = given[REFUSAL]
            if (
                given[TAKEN] == Taken.REFUSED.value
                and type(refusal) is str
                and refusal in Refusal.__members__
            ):
                return refused(Refusal[refusal])
    if reply.status == STATUSES[Taken.COULDNT_CHECK] and _object_from(reply.body) == {
        TAKEN: Taken.COULDNT_CHECK.value
    }:
        return couldnt_check("the instance couldn't check")
    return couldnt_check(f"the instance's reply isn't one of its answers: status {reply.status}")


def _not_given(answer: IntakeAnswer) -> ReadAnswer[Any]:
    return ReadAnswer(answer.taken, refusal=answer.refusal, reason=answer.reason)
