"""What every one of the landlord's asks shares: the name an ask is for, its headers, the
landlord's one refusal, where the landlord credential is placed, and the reading of a reply's
JSON. Each ask's own contract is in its own file: the GitHub token's in `landlord`, the deploy's in
`landlord_deploy`.

- The name: the landlord's for one of the client's resources, a lowercase DNS label
  (`RESOURCE_NAME`), sent as `RESOURCE`. A name of another shape is refused, `not_a_name`, before
  anything is sent.
- `403`: exactly `{"refused": "not_on_the_list"}`, the landlord's one refusal: the name isn't on
  the client's list. It's one reason, so a refusal never tells a client that another's name exists.
"""

import json
import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue

RESOURCE: Final = "resource"
RESOURCE_NAME: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
REFUSED_STATUS: Final = 403
REFUSED_KEY: Final = "refused"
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


def is_a_name(resource: object) -> bool:
    return isinstance(resource, str) and RESOURCE_NAME.fullmatch(resource) is not None


def read_credential(placed: PlacedCredential) -> SecretValue | str:
    """The placed credential's value, or the reason it couldn't be read, which never holds it."""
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
    return answer.value


def is_the_refusal(body: bytes) -> bool:
    """Whether a `403` reply's body is exactly the landlord's one refusal."""
    return object_from(body) == {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}


def object_from(body: bytes) -> dict[str, object] | None:
    """A reply's body as a JSON object that gives each key once and holds no constant that isn't a
    JSON number, or none."""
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
