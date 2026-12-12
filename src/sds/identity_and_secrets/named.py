"""How a call's reply names one of an enum's members: by its value. One home, so every call that
reads a reply back finds a member the same way."""

from enum import Enum


def named[E: Enum](kinds: type[E], value: object) -> E | None:
    """The member of `kinds` whose value is `value`, or None when none has it."""
    return next((each for each in kinds if each.value == value), None)
