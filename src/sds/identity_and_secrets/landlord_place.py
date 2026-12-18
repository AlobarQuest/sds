"""The landlord's contract for placing one secret value in one of the client's containers (D-168),
stated here once. What every ask shares, the name and the one refusal, is in `landlord_replies`;
the body's `name` and `value` keys are the set ask's, in `landlord_set`.

- The ask: one `POST` to `PLACE_PATH` on the landlord's host, with the body `{"resource":
  "<container>", "name": "<secret>", "value": "<value>"}` and nothing else. The container is the
  landlord's name for one of the client's containers. The secret's name fixes the file's path in
  that container: the landlord places the value, as a read-only file only the process's user can
  read, at `/run/sds/<name>`, the folder `sds.instance.places` reads from. So the name is
  `SECRET_NAME`, lowercase letters, digits, and hyphens, starting with a letter, at most
  `LONGEST_SECRET_NAME` characters, and never a path. The instance's caller never asks with the name
  of a file the landlord places when it creates the instance (`RESERVED_NAMES`: its Bitwarden token,
  its landlord credential, and the Warden's stop). The landlord refuses two of them always
  (`NEVER_PLACED`), so no place ask can replace one (rules 18, 35). The Bitwarden token is placed
  through this ask by the process that creates the instance (`PLACED_ONCE`): only where none is
  placed yet, and placed again for the same value, so a retry is safe (rule 21); another value is
  the one refusal, so no ask replaces it. The value is a `SecretValue` whose UTF-8 is at most
  `LARGEST_FILE` bytes, the most a placed file's reader reads. A secret's name or a value of another
  shape is the caller's mistake and raises `ValueError` before anything is sent, in words that hold
  neither. A value that holds the landlord credential couldn't check, and nothing is sent.
- `200`: placed. Exactly `{"resource", "name"}`, each equal to what was asked. The landlord never
  echoes the value.
- `403`: the landlord's one refusal, as for every ask, or `{"refused": "no_id_program"}`: the
  container's image has no `id` program to name its process's user, so it can never take a placed
  secret, and asking again can't change that (`PLACE_REFUSALS`).
- Anything else couldn't check, and the landlord's text never reaches a reason. Asking again with
  the same three is safe and answers placed again (rule 21): the file is replaced with the same
  value. A caller never asks again with an older value after asking with a newer one.

The value goes only into the ask's body (rule 23): no answer, reason, or `repr` holds it, nothing
here logs, and no command line holds it.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
    refusal_named,
)
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY, is_a_value
from sds.identity_and_secrets.outbound import Permit
from sds.identity_and_secrets.placed_file import LARGEST_FILE
from sds.identity_and_secrets.values import SecretValue
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE

PLACE_PATH: Final = "/v1/place-secret"
PLACED_STATUS: Final = 200
SECRET_NAME: Final = re.compile(r"[a-z][a-z0-9-]*")
LONGEST_SECRET_NAME: Final = 63
PLACED_ONCE: Final = frozenset({BITWARDEN_TOKEN_FILE.name})
NEVER_PLACED: Final = frozenset(
    placed.name for placed in (LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE)
)
RESERVED_NAMES: Final = PLACED_ONCE | NEVER_PLACED
PLACE_REFUSALS: Final = frozenset({Refusal.NOT_ON_THE_LIST, Refusal.NO_ID_PROGRAM})


class Place(Enum):
    PLACED = "placed"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class PlaceAnswer:
    """Placed gives the container and the secret's name, never the value; refused gives the
    refusal; couldn't check gives a reason. Each gives nothing else."""

    answer: Place
    container: str | None = None
    name: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Place) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Place`, and its reason is text")
        placed = self.answer is Place.PLACED
        if placed and not (is_a_name(self.container) and is_a_secret_name(self.name)):
            raise ValueError(
                "placed gives a container and a secret's name of the contract's shapes"
            )
        if not placed and (self.container, self.name) != (None, None):
            raise ValueError("only placed gives a container and a secret's name")
        if (self.answer is Place.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("refused gives a refusal; the other answers give none")
        if (self.answer is Place.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def is_a_secret_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and len(name) <= LONGEST_SECRET_NAME
        and SECRET_NAME.fullmatch(name) is not None
        and name not in RESERVED_NAMES
    )


def check_secret(name: object, value: object) -> None:
    """Raises `ValueError`, in words that hold neither, unless `name` is a secret's name and
    `value` is a value of the contract's shapes."""
    if not is_a_secret_name(name):
        raise ValueError(
            "a secret's name is lowercase letters, digits, and hyphens, starting with a letter,"
            f" at most {LONGEST_SECRET_NAME} characters, not one of the instance's own placed files"
        )
    if (
        type(value) is not SecretValue
        or not is_a_value(value.reveal())
        or len(value.reveal().encode()) > LARGEST_FILE
    ):
        raise ValueError(
            f"a placed value is a secret's value that UTF-8 can encode in {LARGEST_FILE} bytes"
        )


def place_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == PLACE_PATH

    return permit


def place_body(container: str, name: str, value: SecretValue) -> dict[str, str]:
    """The ask's body, the one place the value is revealed."""
    return {RESOURCE: container, NAME_KEY: name, VALUE_KEY: value.reveal()}


def place_answer_from(status: int, body: bytes, container: str, name: str) -> PlaceAnswer:
    """The answer the landlord's reply gives to the ask to place `name` in `container`."""
    if status == PLACED_STATUS:
        if object_from(body) != {RESOURCE: container, NAME_KEY: name}:
            return couldnt_place("the landlord's placed isn't exactly the container and name asked")
        return PlaceAnswer(Place.PLACED, container=container, name=name)
    if status == REFUSED_STATUS:
        given = object_from(body)
        refusal = (
            refusal_named(given.get(REFUSED_KEY)) if given and set(given) == {REFUSED_KEY} else None
        )
        if refusal not in PLACE_REFUSALS:
            return couldnt_place("the landlord's 403 reply isn't one of the place ask's refusals")
        return PlaceAnswer(Place.REFUSED, refusal=refusal)
    return couldnt_place(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_place(reason: str) -> PlaceAnswer:
    return PlaceAnswer(Place.COULDNT_CHECK, reason=reason)
