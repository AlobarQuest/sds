"""A rotation's steps as calls: what Make, Verify, Release, and Watch and report ask the secret
store module, and what it replies (the Warden, 2026-12-03, "A rotation changes the credential in
place").

Each ask is one JSON object: `rotation`, the step by its value, and `secret`, the name of the secret
SDS makes for itself that the work rotates; every step after Make's also names `temporary`, the
temporary secret's ID, which Make's reply gave and the record keeps. The reply names the same step,
secret, and temporary, the step's `outcome` by its value, and, for any outcome but done, `why` by
its value. Make's done also names the temporary secret it made. The same answer gives the same text.

A reply never holds a value, a store's or the landlord's reason, or anything else they said (rule
23): `why` is one of `Why`'s fixed values. `read_reply` is strict (rule 30) and never raises on the
reply: text of any other shape, an outcome the step doesn't give, or a step, secret, or temporary
other than the ones asked give couldn't check, in fixed words that never repeat the reply.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.named import named
from sds.instance.setting_names import is_a_name

ROTATION: Final = "rotation"
SECRET: Final = "secret"
TEMPORARY: Final = "temporary"
OUTCOME: Final = "outcome"
WHY: Final = "why"
MAKE_KEYS: Final = frozenset({ROTATION, SECRET})
STEP_KEYS: Final = MAKE_KEYS | {TEMPORARY}


class Step(Enum):
    MAKE = "make the new value"
    CHECK = "check the switch can go ahead"
    SWITCH = "switch to the new value"
    CONFIRM = "confirm Change Manager stayed healthy"
    DELETE = "delete the temporary secret"


class Outcome(Enum):
    DONE = "done"
    FAILED = "failed"
    REFUSED = "refused"
    NOT_PUT_BACK = "the old value isn't back"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a rotation's step has several outcomes; compare it with `is`")


class Why(Enum):
    """Why a step didn't give done, in fixed words."""

    STORE_REFUSED = "the store refused"
    STORE_COULDNT_CHECK = "the store couldn't check"
    NO_MAIN_VALUE = "the store doesn't hold the secret's value"
    NO_TEMPORARY_VALUE = "the store doesn't hold the temporary secret's value"
    THE_SAME_VALUE = "the secret and its temporary secret hold the same value"
    CANT_CHANGE = "SDS can't change the secret"
    CANT_TAKE_BOTH = "the instance doesn't take both values during the switch"
    PLACE_REFUSED = "the landlord refused to place the value"
    PLACE_COULDNT_CHECK = "the landlord couldn't check the place"
    NOT_HEALTHY = "Change Manager isn't healthy"
    HEALTH_COULDNT_CHECK = "Change Manager's health couldn't be checked"
    NEW_REFUSED = "the new value doesn't open the instance's paths"
    OLD_OPENS = "the old value still opens the instance's paths"
    PATHS_COULDNT_CHECK = "whether a value opens the instance's paths couldn't be checked"
    MAIN_NOT_WRITTEN = "the store didn't take the new value into the secret"
    TEMPORARY_NOT_WRITTEN = "the store didn't take the old value into the temporary secret"
    UNREADABLE = "the module's reply isn't the rotation's"


# What each step can give besides done. Make's done gives a temporary secret; nothing else does.
OUTCOMES: Final = {
    Step.MAKE: frozenset({Outcome.REFUSED, Outcome.COULDNT_CHECK}),
    Step.CHECK: frozenset({Outcome.FAILED, Outcome.COULDNT_CHECK}),
    Step.SWITCH: frozenset({Outcome.FAILED, Outcome.NOT_PUT_BACK, Outcome.COULDNT_CHECK}),
    Step.CONFIRM: frozenset({Outcome.FAILED, Outcome.COULDNT_CHECK}),
    Step.DELETE: frozenset({Outcome.REFUSED, Outcome.COULDNT_CHECK}),
}


@dataclass(frozen=True)
class StepAnswer:
    """A step's outcome. Done gives no why, and only Make's done gives a temporary secret's ID;
    every other outcome gives why."""

    outcome: Outcome
    why: Why | None = None
    temporary: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, Outcome):
            raise ValueError("a step's answer is an `Outcome`")
        if (self.outcome is Outcome.DONE) is isinstance(self.why, Why):
            raise ValueError("done gives no why; every other outcome gives one")
        if self.temporary is not None and not (
            self.outcome is Outcome.DONE and _is_an_id(self.temporary)
        ):
            raise ValueError("only done gives a temporary secret, and its ID is text")

    def __bool__(self) -> NoReturn:
        raise TypeError("a step's answer has several outcomes; compare its `outcome` with `is`")


def done(temporary: str | None = None) -> StepAnswer:
    return StepAnswer(Outcome.DONE, temporary=temporary)


def not_done(outcome: Outcome, why: Why) -> StepAnswer:
    return StepAnswer(outcome, why)


def ask(step: Step, secret: str, temporary: str | None = None) -> str:
    """The ask for `step` of the rotation of `secret`. Make names no temporary secret; every other
    step names one. Anything else is refused with `ValueError`."""
    _check_asked(step, secret, temporary)
    return compact_text(_asking(step, secret, temporary))


def asked(text: str) -> tuple[Step, str, str | None]:
    """The step, secret, and temporary an ask names, for the module that's asked. Anything but the
    shape `ask` makes is refused with `ValueError`, in words that don't repeat it."""
    body = object_from(text)
    if body is None or frozenset(body) not in (MAKE_KEYS, STEP_KEYS):
        raise ValueError("the ask isn't a rotation's step")
    step = named(Step, body[ROTATION])
    secret, temporary = body[SECRET], body.get(TEMPORARY)
    if step is None or not _is_asked(step, secret, temporary):
        raise ValueError("the ask isn't a rotation's step")
    assert isinstance(secret, str)
    assert temporary is None or isinstance(temporary, str)
    return step, secret, temporary


def reply(step: Step, secret: str, temporary: str | None, answer: StepAnswer) -> str:
    """The reply's text for `answer` to the ask that named `step`, `secret`, and `temporary`."""
    data: dict[str, object] = {**_asking(step, secret, temporary), OUTCOME: answer.outcome.value}
    if answer.why is not None:
        data[WHY] = answer.why.value
    if answer.temporary is not None:
        data[TEMPORARY] = answer.temporary
    return compact_text(data)


def read_reply(step: Step, secret: str, temporary: str | None, data: str) -> StepAnswer:
    """The answer a reply gives to the ask that named `step`, `secret`, and `temporary`. A reply
    that isn't exactly one is couldn't check, by `Why.UNREADABLE`."""
    unreadable = not_done(Outcome.COULDNT_CHECK, Why.UNREADABLE)
    body = object_from(data)
    if body is None:
        return unreadable
    outcome = named(Outcome, body.get(OUTCOME))
    if outcome is None or (outcome is not Outcome.DONE and outcome not in OUTCOMES[step]):
        return unreadable
    why = named(Why, body.get(WHY))
    made = body.get(TEMPORARY) if step is Step.MAKE else None
    if made is not None and not _is_an_id(made):
        return unreadable
    try:
        answer = StepAnswer(outcome, why, made if isinstance(made, str) else None)
    except ValueError:
        # Not swallowed: a reply whose parts don't make an answer is couldn't check.
        return unreadable
    if made is None and step is Step.MAKE and outcome is Outcome.DONE:
        return unreadable
    if body != {**_asking(step, secret, temporary), **_said(answer)}:
        return unreadable
    return answer


def _said(answer: StepAnswer) -> dict[str, object]:
    said: dict[str, object] = {OUTCOME: answer.outcome.value}
    if answer.why is not None:
        said[WHY] = answer.why.value
    if answer.temporary is not None:
        said[TEMPORARY] = answer.temporary
    return said


def _asking(step: Step, secret: str, temporary: str | None) -> dict[str, object]:
    asking: dict[str, object] = {ROTATION: step.value, SECRET: secret}
    if temporary is not None:
        asking[TEMPORARY] = temporary
    return asking


def _check_asked(step: object, secret: object, temporary: object) -> None:
    if type(step) is not Step or not _is_asked(step, secret, temporary):
        raise ValueError(
            "a rotation's step names its secret, and every step after Make's its temporary secret"
        )


def _is_asked(step: Step, secret: object, temporary: object) -> bool:
    if not is_a_name(secret):
        return False
    return temporary is None if step is Step.MAKE else _is_an_id(temporary)


def _is_an_id(text: object) -> bool:
    return isinstance(text, str) and bool(text.strip()) and text == text.strip()
