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
from typing import Final, NoReturn

from sds.identity_and_secrets.landlord_replies import (
    HEADERS,
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    RESOURCE_NAME,
    CredentialAnswer,
    PlacedCredential,
    Refusal,
    is_a_name,
    is_the_refusal,
    object_from,
    read_credential,
)
from sds.identity_and_secrets.outbound import HOST, NoAnswer, Outbound, Permit, Refused, seconds
from sds.identity_and_secrets.values import SecretValue, scrub

# The names the asks share are at home in `landlord_replies`; they're given here too, so a part
# that asks for a token imports the token ask's whole contract from one place.
__all__ = [
    "EXPIRES_AT",
    "GITHUB_TOKEN_PATH",
    "HEADERS",
    "LONGEST_LIFETIME",
    "LONGEST_TOKEN",
    "REFUSED_KEY",
    "REFUSED_STATUS",
    "REPOSITORY",
    "RESOURCE",
    "RESOURCE_NAME",
    "TOKEN",
    "TOKEN_STATUS",
    "CredentialAnswer",
    "GitHubToken",
    "GitHubTokenAnswer",
    "LandlordCaller",
    "PlacedCredential",
    "Refusal",
    "permit_for",
]

GITHUB_TOKEN_PATH: Final = "/v1/github-token"
TOKEN_STATUS: Final = 200
TOKEN: Final = "token"
REPOSITORY: Final = "repository"
EXPIRES_AT: Final = "expires_at"
TOKEN_CHARACTERS: Final = re.compile(r"[\x21-\x7e]+")
LONGEST_TOKEN: Final = 255
# GitHub's installation token lasts an hour; five minutes more allows for clocks that differ.
LONGEST_LIFETIME: Final = timedelta(minutes=65)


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
        if not is_a_name(resource):
            return GitHubTokenAnswer(GitHubToken.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return _couldnt(credential)
        answer = self._ask(resource, expected, now, credential)
        return replace(answer, reason=scrub(answer.reason, [credential]))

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
    parsed = object_from(body)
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
    if not is_the_refusal(body):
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


def _couldnt(reason: str) -> GitHubTokenAnswer:
    return GitHubTokenAnswer(GitHubToken.COULDNT_CHECK, reason=reason)
