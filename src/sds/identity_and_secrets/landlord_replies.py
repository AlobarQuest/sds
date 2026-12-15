"""What every one of the landlord's asks shares: the name an ask is for, its headers, the
landlord's one refusal, how an expiry is read, and where the landlord credential is placed. Each
ask's own contract is in its own file: the GitHub token's in `landlord`, the deploy's in
`landlord_deploy`, the set's in `landlord_set`, the launch's start and remove in
`landlord_launch`, its run and close in `landlord_launch_run`, and its read-out in
`landlord_launch_read`.

- The module: the landlord caller is part of the secret store module (D-130), so a call that asks
  the landlord is a module call to `MODULE`. Each call's reply names its answer by its value as
  `ANSWER`, and a refusal by its value as `REFUSED_KEY` (`refusal_named` reads it back).

- The name: the landlord's for one of the client's resources, a lowercase DNS label
  (`RESOURCE_NAME`), sent as `RESOURCE`. A name of another shape is refused, `not_a_name`, before
  anything is sent.
- `403`: exactly `{"refused": "not_on_the_list"}`, the landlord's one refusal: the name isn't on
  the client's list. It's one reason, so a refusal never tells a client that another's name exists.
- An expiry: ISO 8601 with a zone, sent as `EXPIRES_AT` (`zoned_time` reads it).
- The landlord credential: the landlord generates it while it creates the instance (D-126), in one
  shape, `LANDLORD_CREDENTIAL`: `sdsl_` and 43 characters of base64url (32 random bytes, without
  padding). The shape is declared once, in the checks foundation's list of secret shapes, so the
  record's screen knows it; a placed credential of another shape is refused (`read_credential`)
  before anything is sent.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.checks.json_object import object_from
from sds.checks.secret_shapes import LANDLORD_CREDENTIAL
from sds.identity_and_secrets.named import named
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue

MODULE: Final = "secret-store"
RESOURCE: Final = "resource"
RESOURCE_NAME: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
REFUSED_STATUS: Final = 403
REFUSED_KEY: Final = "refused"
ANSWER: Final = "answer"
EXPIRES_AT: Final = "expires_at"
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
    """Where the instance's landlord credential is placed, beside the Bitwarden token.
    `PlacedFile` (`placed_file`) reads it; the wiring passes the path. Whatever isn't a
    `CredentialAnswer`, or raises, couldn't check."""

    def read(self) -> object: ...


def is_a_name(resource: object) -> bool:
    return isinstance(resource, str) and RESOURCE_NAME.fullmatch(resource) is not None


def read_credential(placed: PlacedCredential) -> SecretValue | str:
    """The placed credential's value, or the reason it couldn't be read, which never holds it. A
    value not of `LANDLORD_CREDENTIAL` couldn't be read."""
    try:
        answer = placed.read()
    except Exception as error:
        # Not swallowed: a source that fails is couldn't check, naming only the error's type,
        # since its text can hold where the credential is or the value itself.
        return f"the landlord credential couldn't be read: {type(error).__name__}"
    if not isinstance(answer, CredentialAnswer):
        return "the landlord credential's source gave what isn't an answer"
    if answer.answer is Read.NOT_THERE:
        return "the landlord credential isn't there"
    if answer.answer is Read.COULDNT_CHECK or answer.value is None:
        return "the landlord credential couldn't be read"
    if LANDLORD_CREDENTIAL.fullmatch(answer.value.reveal()) is None:
        return "the landlord credential isn't of its shape"
    return answer.value


def is_the_refusal(body: bytes) -> bool:
    """Whether a `403` reply's body is exactly the landlord's one refusal."""
    return object_from(body) == {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}


def refusal_named(value: object) -> Refusal | None:
    """The refusal whose value is `value`, or None when no refusal has it."""
    return named(Refusal, value)


def zoned_time(text: object) -> datetime | None:
    """The ISO 8601 time with a zone that `text` is, or None when it isn't one."""
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        # Not swallowed: text that isn't a time is couldn't check, which the caller gives.
        return None
    return parsed if parsed.utcoffset() is not None else None
