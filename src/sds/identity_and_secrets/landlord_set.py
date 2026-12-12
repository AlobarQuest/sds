"""The landlord's contract for setting one named variable of one of the client's apps, stated here
once. What every ask shares, the name and the one refusal, is in `landlord_replies`.

- The ask: one `POST` to `SET_PATH` on the landlord's host, with the body
  `{"resource": "<name>", "name": "<variable>", "value": "<value>"}` and nothing else. The name is
  the landlord's for one of the client's apps. The variable's name is an environment variable's
  (`VARIABLE_NAME`, at most `LONGEST_VARIABLE_NAME` characters), the only kind of named setting the
  app has; the value is text, not blank, that UTF-8 can encode. A variable's name or a value of
  another shape is the caller's mistake and raises `ValueError` before anything is sent, in words
  that hold neither. A value that holds the landlord credential couldn't check, and nothing is sent.
- `200`: set. Exactly `{"resource", "name"}`, each equal to what was asked: a set of another app's
  variable, or of another variable, isn't the set asked for. The landlord never echoes the value.
- `403`: the landlord's one refusal, as for every ask.
- Anything else couldn't check, and the landlord's text never reaches a reason. Asking again with
  the same name, variable, and value is safe and answers set again (rule 21); there's no
  "unchanged" answer. The landlord keeps the last set, so a retry is safe only while no set of
  another value for the same variable has come between: a caller never asks again for an older
  value after asking for a newer one.

A secret is never set this way (rule 23): that stays the secret store module's work. The value is no
secret, but no answer, reason, or `repr` holds it, since an answer gives only what was set, by name.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
    is_the_refusal,
)
from sds.identity_and_secrets.outbound import Permit

SET_PATH: Final = "/v1/set-variable"
NAME_KEY: Final = "name"
VALUE_KEY: Final = "value"
SET_STATUS: Final = 200
VARIABLE_NAME: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LONGEST_VARIABLE_NAME: Final = 128


class SetVariable(Enum):
    SET = "set"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class SetAnswer:
    """Set gives the name and the variable's name, never the value; refused gives the refusal;
    couldn't check gives a reason. Each gives nothing else."""

    answer: SetVariable
    resource: str | None = None
    name: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, SetVariable) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `SetVariable`, and its reason is text")
        is_set = self.answer is SetVariable.SET
        if is_set and not (is_a_name(self.resource) and is_a_variable_name(self.name)):
            raise ValueError("set gives a name and a variable's name of the contract's shapes")
        if not is_set and (self.resource, self.name) != (None, None):
            raise ValueError("only set gives a name and a variable's name")
        if (self.answer is SetVariable.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("refused gives a refusal; the other answers give none")
        if (self.answer is SetVariable.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def is_a_variable_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and len(name) <= LONGEST_VARIABLE_NAME
        and VARIABLE_NAME.fullmatch(name) is not None
    )


def is_a_value(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode()
    except UnicodeEncodeError:
        # Not swallowed: text UTF-8 can't encode is no value, which the caller raises as its
        # mistake. The error's own text repeats the value, so it isn't kept.
        return False
    return True


def check_variable(name: object, value: object) -> None:
    """Raises `ValueError`, in words that hold neither, unless `name` is a variable's name and
    `value` is a value of the contract's shapes."""
    if not is_a_variable_name(name):
        raise ValueError(
            "a variable's name is letters, digits, and underscores, not starting with a digit, "
            f"at most {LONGEST_VARIABLE_NAME} characters"
        )
    if not is_a_value(value):
        raise ValueError("a variable's value is text, not blank, that UTF-8 can encode")


def set_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == SET_PATH

    return permit


def set_echo(resource: str, name: str) -> dict[str, str]:
    """What a set echoes back: the ask's body without the value."""
    return {RESOURCE: resource, NAME_KEY: name}


def set_body(resource: str, name: str, value: str) -> dict[str, str]:
    """The ask's body."""
    return set_echo(resource, name) | {VALUE_KEY: value}


def set_answer_from(status: int, body: bytes, resource: str, name: str) -> SetAnswer:
    """The answer the landlord's reply gives to the ask to set `name` on `resource`."""
    if status == SET_STATUS:
        if object_from(body) != set_echo(resource, name):
            return couldnt_set("the landlord's set isn't exactly the name and the variable asked")
        return SetAnswer(SetVariable.SET, resource=resource, name=name)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_set("the landlord's 403 reply isn't the contract's one refusal")
        return SetAnswer(SetVariable.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_set(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_set(reason: str) -> SetAnswer:
    return SetAnswer(SetVariable.COULDNT_CHECK, reason=reason)
