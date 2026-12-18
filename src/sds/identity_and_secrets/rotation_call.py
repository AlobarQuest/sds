"""A rotation's steps as calls: what Make, Verify, Release, and Watch and report ask the secret
store module, and what it replies (the Warden, 2026-12-03, "A rotation changes the credential in
place").

Each ask is one JSON object: `rotation`, the step by its value, and `secret`, the name of the secret
SDS makes for itself that the work rotates; every step after Make's also names `temporary`, the
temporary secret's ID, which Make's reply gave and the record keeps. The keep and the switch name
`new`, the new value's fingerprint, which Make's reply gave too, so a step asked again can tell the
new value from the old wherever the store holds them; the switch also names `kept`, the ID of the
old value's copy and fingerprint, which the keep's reply gave, and the copy's delete names the copy
as its `temporary`.
The reply names the same step, secret, and temporary, the step's `outcome` by its value, and, for
any outcome but done, `why` by its value. Make's done also names the temporary secret it made and
the new value's fingerprint; the keep's done names the copy it made as `kept`, with the old and new
values' fingerprints, so the record names the swap before its first write. The same answer gives
the same text.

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
from sds.identity_and_secrets.values import SHA256, Fingerprint
from sds.instance.setting_names import is_a_name

ROTATION: Final = "rotation"
SECRET: Final = "secret"
TEMPORARY: Final = "temporary"
OUTCOME: Final = "outcome"
WHY: Final = "why"
NEW: Final = "new"
KEPT: Final = "kept"
OLD: Final = "old"
MAKE_KEYS: Final = frozenset({ROTATION, SECRET})
STEP_KEYS: Final = MAKE_KEYS | {TEMPORARY}
KEEP_KEYS: Final = STEP_KEYS | {NEW}
SWITCH_KEYS: Final = KEEP_KEYS | {KEPT, OLD}
# Each shape a step's ask has: Make's, the keep's, the switch's, and every other step's.
ASK_KEYS: Final = (MAKE_KEYS, STEP_KEYS, KEEP_KEYS, SWITCH_KEYS)


class Step(Enum):
    MAKE = "make the new value"
    CHECK = "check the switch can go ahead"
    KEEP = "keep a copy of the old value"
    SWITCH = "switch to the new value"
    CONFIRM = "confirm Change Manager stayed healthy"
    DELETE = "delete the temporary secret"
    DELETE_KEPT = "delete the old value's copy"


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
    A_VALUE_KEPT_NOWHERE = "the store doesn't hold both values, so one of them is kept nowhere"
    UNREADABLE = "the module's reply isn't the rotation's"


# What each step can give besides done. Make's done gives a temporary secret; nothing else does.
OUTCOMES: Final = {
    Step.MAKE: frozenset({Outcome.REFUSED, Outcome.COULDNT_CHECK}),
    Step.CHECK: frozenset({Outcome.FAILED, Outcome.COULDNT_CHECK}),
    Step.KEEP: frozenset({Outcome.REFUSED, Outcome.NOT_PUT_BACK, Outcome.COULDNT_CHECK}),
    Step.SWITCH: frozenset({Outcome.FAILED, Outcome.NOT_PUT_BACK, Outcome.COULDNT_CHECK}),
    Step.CONFIRM: frozenset({Outcome.FAILED, Outcome.COULDNT_CHECK}),
    Step.DELETE: frozenset({Outcome.REFUSED, Outcome.COULDNT_CHECK}),
    Step.DELETE_KEPT: frozenset({Outcome.REFUSED, Outcome.COULDNT_CHECK}),
}


# The steps whose ask names the new value's fingerprint.
NAMES_THE_NEW: Final = frozenset({Step.KEEP, Step.SWITCH})
# What each step's done reply names beside the ask: Make's temporary secret, the keep's copy.
GIVES: Final = {Step.MAKE: frozenset({TEMPORARY, NEW}), Step.KEEP: frozenset({KEPT, NEW, OLD})}


@dataclass(frozen=True)
class StepAnswer:
    """A step's outcome. Done gives no why; every other outcome gives why. Only Make's done gives a
    temporary secret's ID and the new value's fingerprint, and only the keep's done gives the
    copy's ID (`kept`) with the new and old values' fingerprints."""

    outcome: Outcome
    why: Why | None = None
    temporary: str | None = None
    new: Fingerprint | None = None
    kept: str | None = None
    old: Fingerprint | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, Outcome):
            raise ValueError("a step's answer is an `Outcome`")
        if (self.outcome is Outcome.DONE) is isinstance(self.why, Why):
            raise ValueError("done gives no why; every other outcome gives one")
        given = (self.temporary, self.new, self.kept, self.old)
        if given == (None, None, None, None):
            return
        made = _is_an_id(self.temporary) and (self.kept, self.old) == (None, None)
        kept = self.temporary is None and _is_an_id(self.kept) and type(self.old) is Fingerprint
        if not (self.outcome is Outcome.DONE and type(self.new) is Fingerprint and made != kept):
            raise ValueError(
                "only done gives a temporary secret, or a copy of the old value, its ID as text,"
                " with the values' fingerprints"
            )

    def __bool__(self) -> NoReturn:
        raise TypeError("a step's answer has several outcomes; compare its `outcome` with `is`")


def done(
    temporary: str | None = None,
    new: Fingerprint | None = None,
    *,
    kept: str | None = None,
    old: Fingerprint | None = None,
) -> StepAnswer:
    return StepAnswer(Outcome.DONE, temporary=temporary, new=new, kept=kept, old=old)


def not_done(outcome: Outcome, why: Why) -> StepAnswer:
    return StepAnswer(outcome, why)


def ask(
    step: Step,
    secret: str,
    temporary: str | None = None,
    new: Fingerprint | None = None,
    kept: str | None = None,
    old: Fingerprint | None = None,
) -> str:
    """The ask for `step` of the rotation of `secret`. Make names no temporary secret; every other
    step names one; the keep and the switch name the new value's fingerprint too, and the switch
    the old value's copy and fingerprint. Anything else is refused with `ValueError`."""
    _check_asked(step, secret, temporary)
    if (step in NAMES_THE_NEW) is not (type(new) is Fingerprint):
        raise ValueError(
            "the keep and the switch alone name the new value with their temporary secret"
        )
    if (step is Step.SWITCH) is not (_is_an_id(kept) and type(old) is Fingerprint):
        raise ValueError("the switch alone names the old value's copy with its temporary secret")
    asking = _asking(step, secret, temporary)
    if new is not None:
        asking[NEW] = new.sha256
    if kept is not None and old is not None:
        asking[KEPT] = kept
        asking[OLD] = old.sha256
    return compact_text(asking)


def asked(text: str) -> tuple[Step, str, str | None]:
    """The step, secret, and temporary an ask names, for the module that's asked. Anything but the
    shape `ask` makes is refused with `ValueError`, in words that don't repeat it."""
    body = object_from(text)
    if body is None or frozenset(body) not in ASK_KEYS:
        raise ValueError("the ask isn't a rotation's step")
    step = named(Step, body[ROTATION])
    secret, temporary = body[SECRET], body.get(TEMPORARY)
    if step is None or not _is_asked(step, secret, temporary):
        raise ValueError("the ask isn't a rotation's step")
    if (step in NAMES_THE_NEW) is not (NEW in body) or (step is Step.SWITCH) is not (KEPT in body):
        raise ValueError("the ask isn't a rotation's step")
    if NEW in body and not _is_a_fingerprint(body[NEW]):
        raise ValueError("the ask isn't a rotation's step")
    if KEPT in body and not (_is_an_id(body[KEPT]) and _is_a_fingerprint(body.get(OLD))):
        raise ValueError("the ask isn't a rotation's step")
    assert isinstance(secret, str)
    assert temporary is None or isinstance(temporary, str)
    return step, secret, temporary


def new_asked(text: str) -> Fingerprint:
    """The new value's fingerprint a keep's or a switch's ask names. Any other ask is refused as
    `asked` refuses one."""
    step, _, _ = asked(text)
    if step not in NAMES_THE_NEW:
        raise ValueError("the ask isn't a rotation's step to keep or switch")
    body = object_from(text)
    assert body is not None
    new = body[NEW]
    assert isinstance(new, str)
    return Fingerprint(new)


def kept_asked(text: str) -> tuple[str, Fingerprint]:
    """The old value's copy and fingerprint a switch's ask names. Any other ask is refused as
    `asked` refuses one."""
    step, _, _ = asked(text)
    if step is not Step.SWITCH:
        raise ValueError("the ask isn't a rotation's step to switch")
    body = object_from(text)
    assert body is not None
    kept, old = body[KEPT], body[OLD]
    assert isinstance(kept, str) and isinstance(old, str)
    return kept, Fingerprint(old)


def reply(step: Step, secret: str, temporary: str | None, answer: StepAnswer) -> str:
    """The reply's text for `answer` to the ask that named `step`, `secret`, and `temporary`."""
    return compact_text({**_asking(step, secret, temporary), **_said(answer)})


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
    gives = GIVES.get(step, frozenset())
    named_ids = {key: body.get(key) for key in gives}
    if outcome is Outcome.DONE and any(each is None for each in named_ids.values()):
        return unreadable
    if outcome is not Outcome.DONE and any(each is not None for each in named_ids.values()):
        return unreadable
    try:
        answer = StepAnswer(
            outcome,
            why,
            _text_or_none(named_ids.get(TEMPORARY)),
            _fingerprint_or_none(named_ids.get(NEW)),
            _text_or_none(named_ids.get(KEPT)),
            _fingerprint_or_none(named_ids.get(OLD)),
        )
    except ValueError:
        # Not swallowed: a reply whose parts don't make an answer is couldn't check.
        return unreadable
    if body != {**_asking(step, secret, temporary), **_said(answer)}:
        return unreadable
    return answer


def _said(answer: StepAnswer) -> dict[str, object]:
    said: dict[str, object] = {OUTCOME: answer.outcome.value}
    if answer.why is not None:
        said[WHY] = answer.why.value
    return {**said, **_made(answer)}


def _made(answer: StepAnswer) -> dict[str, object]:
    """What Make's done names, the temporary secret and the new value's fingerprint, or the keep's,
    the copy and the new and old values' fingerprints."""
    made: dict[str, object] = {}
    if answer.temporary is not None:
        made[TEMPORARY] = answer.temporary
    if answer.kept is not None:
        made[KEPT] = answer.kept
    if answer.new is not None:
        made[NEW] = answer.new.sha256
    if answer.old is not None:
        made[OLD] = answer.old.sha256
    return made


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _fingerprint_or_none(value: object) -> Fingerprint | None:
    return Fingerprint(value) if isinstance(value, str) and _is_a_fingerprint(value) else None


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


def _is_a_fingerprint(text: object) -> bool:
    return isinstance(text, str) and SHA256.fullmatch(text) is not None


def _is_an_id(text: object) -> bool:
    return isinstance(text, str) and bool(text.strip()) and text == text.strip()
