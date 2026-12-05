"""The landlord caller, part of the secret store module (D-130): the one part that reads the
instance's landlord credential and makes the landlord's asks. Another part asks it for what it
needs and gets back only that.

The credential is good only at the landlord (D-126). It's read from where it's placed at each ask,
and no copy is kept between asks; it goes only into the Authorization header, through the outbound
guard, and is scrubbed from every reason (rule 23).

The landlord's contract for a short-lived GitHub token, stated here once:

- The ask: one `POST` to `GITHUB_TOKEN_PATH` on the landlord's host, with the body
  `{"resource": "<name>"}` and nothing else. The name is the landlord's for one of the client's
  repositories, a lowercase DNS label (`RESOURCE_NAME`). A name of another shape is refused,
  `not_a_name`, before anything is sent. The guard never sends a POST twice; asking again is the
  caller's choice and is safe: the landlord gives a new token, and the old one expires (rule 21).
- `200`: exactly `{"token", "repository", "expires_at"}`. The token is text of printable ASCII,
  at most `LONGEST_TOKEN` characters; the repository is `owner/name`; the expiry is ISO 8601 with
  a zone, after the time asked and no more than `LONGEST_LIFETIME` after it.
- `403`: exactly `{"refused": "not_on_the_list"}`, the landlord's one refusal: the name isn't on
  the client's list. It's one reason, so a refusal never tells a client that another's name exists.
- Anything else couldn't check: another status, another body, or a token for a repository other
  than the one the caller expects the name to stand for (rule 30). The landlord's text never
  reaches a reason.
"""

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.identity_and_secrets.outbound import HOST, NoAnswer, Outbound, Permit, Refused, seconds
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue, scrub

GITHUB_TOKEN_PATH: Final = "/v1/github-token"
RESOURCE: Final = "resource"
RESOURCE_NAME: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
TOKEN_STATUS: Final = 200
TOKEN: Final = "token"
REPOSITORY: Final = "repository"
EXPIRES_AT: Final = "expires_at"
REFUSED_STATUS: Final = 403
REFUSED_KEY: Final = "refused"
TOKEN_CHARACTERS: Final = re.compile(r"[\x21-\x7e]+")
LONGEST_TOKEN: Final = 255
# GitHub's installation token lasts an hour; five minutes more allows for clocks that differ.
LONGEST_LIFETIME: Final = timedelta(minutes=65)
HEADERS: Final = {"Content-Type": "application/json", "User-Agent": "sds-landlord-caller/1"}


class Refusal(Enum):
    NOT_ON_THE_LIST = "not_on_the_list"
    NOT_A_NAME = "not_a_name"


@dataclass(frozen=True)
class CredentialAnswer:
    """The placed credential's source's answer: the value, not there, or couldn't check. `Read`
    is the store's; `StoreAnswer` isn't used, since this credential has no secret's name."""

    answer: Read
    value: SecretValue | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Read) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Read`, and its reason is text")
        expected = SecretValue if self.answer is Read.THE_VALUE else type(None)
        if type(self.value) is not expected:
            raise ValueError("only the value holds a secret's value, and it always does")
        if (self.answer is Read.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `answer` with `is`")


class PlacedCredential(Protocol):
    """Where the instance's landlord credential is placed, beside the Bitwarden token. What it
    reads is the wiring's. Whatever isn't a `CredentialAnswer`, or raises, couldn't check."""

    def read(self) -> object: ...


class GitHubToken(Enum):
    A_TOKEN = "a token"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class GitHubTokenAnswer:
    """A token gives the token, its repository, and its expiry; refused gives the refusal;
    couldn't check gives a reason. Each gives nothing else."""

    answer: GitHubToken
    token: SecretValue | None = None
    repository: str | None = None
    expires_at: datetime | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, GitHubToken) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `GitHubToken`, and its reason is text")
        complete = (
            isinstance(self.token, SecretValue)
            and isinstance(self.repository, str)
            and bool(self.repository.strip())
            and isinstance(self.expires_at, datetime)
            and self.expires_at.utcoffset() is not None
        )
        given = (self.token, self.repository, self.expires_at) != (None, None, None)
        if (complete if self.answer is GitHubToken.A_TOKEN else given) is not (
            self.answer is GitHubToken.A_TOKEN
        ):
            raise ValueError("only a token gives a token, its repository, and a zoned expiry")
        if (self.answer is GitHubToken.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("refused gives a refusal; the other answers give none")
        if self.refusal is not None and self.answer is not GitHubToken.REFUSED:
            raise ValueError("only refused gives a refusal")
        if (self.answer is GitHubToken.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == GITHUB_TOKEN_PATH

    return permit


class LandlordCaller:
    def __init__(
        self, host: str, credential: PlacedCredential, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(host, str) or HOST.fullmatch(host) is None:
            raise ValueError("a host is a lowercase DNS name, with no port")
        if not callable(getattr(credential, "read", None)):
            raise ValueError("a caller takes where its credential is placed, as a source")
        if not isinstance(outbound, Outbound):
            raise ValueError("a caller sends through the outbound guard")
        self._host = host
        self._credential = credential
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._permit = permit_for(host)

    def __repr__(self) -> str:
        return f"LandlordCaller({self._host})"

    def github_token(self, resource: str, expected: str, now: datetime) -> GitHubTokenAnswer:
        """A short-lived GitHub token for the repository the landlord names `resource`, which the
        caller expects is `expected` (`owner/name`, never sent), checked against `now`."""
        if not isinstance(expected, str) or not expected.strip():
            raise ValueError("an expected repository is text, as owner/name")
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError("the time asked is a datetime with a zone")
        if not isinstance(resource, str) or RESOURCE_NAME.fullmatch(resource) is None:
            return GitHubTokenAnswer(GitHubToken.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = self._read_credential()
        if isinstance(credential, GitHubTokenAnswer):
            return credential
        answer = self._ask(resource, expected, now, credential)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def _read_credential(self) -> SecretValue | GitHubTokenAnswer:
        try:
            placed = self._credential.read()
        except Exception as error:
            # Not swallowed: a source that fails is couldn't check, naming only the error's type,
            # since its text can hold where the credential is or the value itself.
            return _couldnt(f"the landlord credential couldn't be read: {type(error).__name__}")
        if not isinstance(placed, CredentialAnswer):
            return _couldnt("the landlord credential's source gave what isn't an answer")
        if placed.answer is Read.NOT_THERE:
            return _couldnt("the landlord credential isn't there")
        if placed.answer is Read.COULDNT_CHECK or placed.value is None:
            return _couldnt("the landlord credential couldn't be read")
        return placed.value

    def _ask(
        self, resource: str, expected: str, now: datetime, credential: SecretValue
    ) -> GitHubTokenAnswer:
        try:
            reply = self._outbound.send(
                "POST",
                self._host,
                GITHUB_TOKEN_PATH,
                query=(),
                headers=HEADERS,
                permit=self._permit,
                credential=credential,
                body=json.dumps({RESOURCE: resource}).encode(),
                timeout=self._timeout,
            )
        except (Refused, ValueError) as refusal:
            # Not swallowed: the guard refused before sending, so nothing was checked.
            return _couldnt(f"the guard refused the ask: {refusal}")
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            return _couldnt(f"the landlord gave no answer: {failure}")
        if reply.status == TOKEN_STATUS:
            return _token_from(reply.body, expected, now)
        if reply.status == REFUSED_STATUS:
            return _refusal_from(reply.body)
        return _couldnt(f"the landlord answered {reply.status}, which its contract doesn't name")


def _token_from(body: bytes, expected: str, now: datetime) -> GitHubTokenAnswer:
    parsed = _object_from(body)
    if parsed is None or set(parsed) != {TOKEN, REPOSITORY, EXPIRES_AT}:
        return _couldnt("the landlord's token reply doesn't have exactly the contract's keys")
    text = parsed[TOKEN]
    if not isinstance(text, str) or not _is_a_token(text):
        return _couldnt("the landlord's token isn't printable text within the longest length")
    token = SecretValue(text)
    answer = _checked(token, parsed[REPOSITORY], parsed[EXPIRES_AT], expected, now)
    return replace(answer, reason=scrub(answer.reason, [token]))


def _checked(
    token: SecretValue, repository: object, expires_at: object, expected: str, now: datetime
) -> GitHubTokenAnswer:
    if not isinstance(repository, str):
        return _couldnt("the landlord's repository isn't text")
    if repository != expected:
        return _couldnt("the landlord's token is for another repository than the one expected")
    expiry = _zoned_time(expires_at)
    if expiry is None:
        return _couldnt("the landlord's expiry isn't an ISO 8601 time with a zone")
    if expiry <= now:
        return _couldnt("the landlord's token expires at or before the time asked")
    if expiry - now > LONGEST_LIFETIME:
        return _couldnt("the landlord's token outlives the contract's longest lifetime")
    return GitHubTokenAnswer(
        GitHubToken.A_TOKEN, token=token, repository=repository, expires_at=expiry
    )


def _refusal_from(body: bytes) -> GitHubTokenAnswer:
    if _object_from(body) != {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}:
        return _couldnt("the landlord's 403 reply isn't the contract's one refusal")
    return GitHubTokenAnswer(GitHubToken.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)


def _is_a_token(text: str) -> bool:
    return len(text) <= LONGEST_TOKEN and TOKEN_CHARACTERS.fullmatch(text) is not None


def _zoned_time(text: object) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        # Not swallowed: text that isn't a time is couldn't check, which the caller gives.
        return None
    return parsed if parsed.utcoffset() is not None else None


def _object_from(body: bytes) -> dict[str, object] | None:
    try:
        parsed = json.loads(body, parse_constant=_refuse_constant, object_pairs_hook=_once_each)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't JSON, gives a key twice, or nests too deep to read is
        # couldn't check, which the caller gives.
        return None
    return parsed if isinstance(parsed, dict) else None


def _once_each(pairs: list[tuple[str, object]]) -> dict[str, object]:
    given = dict(pairs)
    if len(given) != len(pairs):
        raise ValueError("a key is given twice")
    return given


def _refuse_constant(constant: str) -> object:
    raise ValueError(f"{constant} isn't a JSON number")


def _couldnt(reason: str) -> GitHubTokenAnswer:
    return GitHubTokenAnswer(GitHubToken.COULDNT_CHECK, reason=reason)
