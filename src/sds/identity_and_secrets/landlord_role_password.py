"""The landlord's contract for changing one database role's password, stated here once, and its
caller, part of the secret store module's landlord caller (D-130). What every ask shares, the name,
the one refusal, and how an ask is sent (`Asker`), is in `landlord_replies`.

- The ask: one `POST` to `ROLE_PASSWORD_PATH` on the landlord's host, with the body
  `{"resource": "<name>", "verifier": "<verifier>"}` and nothing else. The name is the landlord's
  for the client's record. The ask names no role, host, or database: the landlord takes them from
  its own list. The verifier is the new password's (`scram`), so the password itself never leaves
  the instance; one of another shape is the caller's mistake and raises `ValueError`, in words that
  don't hold it, before anything is sent.
- `200`: changed. Exactly `{"resource"}`, equal to what was asked. The verifier is never echoed.
- `403`: the landlord's one refusal.
- Anything else couldn't check: the password may have changed. The landlord's text never reaches a
  reason. Asking again with the same password is safe, and answers changed again (rule 21).
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import check_rest
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_STATUS,
    RESOURCE,
    Asker,
    Refusal,
    is_a_name,
    is_the_refusal,
)
from sds.identity_and_secrets.scram import is_a_verifier
from sds.identity_and_secrets.values import SecretValue

ROLE_PASSWORD_PATH: Final = "/v1/role-password"
VERIFIER_KEY: Final = "verifier"
ROLE_PASSWORD_KEYS: Final = frozenset({RESOURCE, VERIFIER_KEY})
CHANGED_STATUS: Final = 200


class RolePassword(Enum):
    CHANGED = "changed"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class RolePasswordAnswer:
    """Refused gives the refusal; couldn't check gives a reason. Changed gives neither."""

    answer: RolePassword
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, RolePassword) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `RolePassword`, and its reason is text")
        refused = self.answer is RolePassword.REFUSED
        check_rest(refused, self.answer is RolePassword.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def role_password_answer_from(status: int, body: bytes, resource: str) -> RolePasswordAnswer:
    """The answer the landlord's reply gives to the ask for `resource`."""
    if status == CHANGED_STATUS:
        if object_from(body) != {RESOURCE: resource}:
            return couldnt_change("the landlord's changed isn't exactly the name asked")
        return RolePasswordAnswer(RolePassword.CHANGED)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_change("the landlord's 403 reply isn't the contract's one refusal")
        return RolePasswordAnswer(RolePassword.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_change(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_change(reason: str) -> RolePasswordAnswer:
    return RolePasswordAnswer(RolePassword.COULDNT_CHECK, reason=reason)


class RolePasswordCaller:
    """Asks the landlord to change the password of a client's record's role, through `asker`."""

    def __init__(self, asker: Asker) -> None:
        if not isinstance(asker, Asker):
            raise ValueError("a caller sends through an `Asker`")
        self._asker = asker

    def __repr__(self) -> str:
        return f"RolePasswordCaller({self._asker!r})"

    def change(self, resource: str, verifier: SecretValue) -> RolePasswordAnswer:
        """Asks the landlord to give the role of the record it names `resource` the password
        `verifier` is of."""
        if type(verifier) is not SecretValue or not is_a_verifier(verifier.reveal()):
            raise ValueError("a role's password is changed with its verifier")
        if not is_a_name(resource):
            return RolePasswordAnswer(RolePassword.REFUSED, refusal=Refusal.NOT_A_NAME)
        body = {RESOURCE: resource, VERIFIER_KEY: verifier.reveal()}
        reply = self._asker.ask(ROLE_PASSWORD_PATH, body)
        if isinstance(reply, str):
            return couldnt_change(reply)
        return role_password_answer_from(reply.status, reply.body, resource)
