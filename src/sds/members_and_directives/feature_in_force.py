"""Whether a feature is on for a member, by the onboarding in force: on, off, or couldn't check
(build quality 2).

`MembersOnTheRecord.feature` is the one reader. Off is an answer of its own, never couldn't check: a
caller does nothing for an off feature, and raises nothing. For couldn't check it does nothing
either, and raises it as it raises what else it couldn't read. A part of the footprint that says
what's off, such as Release's (`footprint.Deploys.off`), is read from the same onboarding in force,
so a part and its features never disagree; one that can't be read raises.
"""

from dataclasses import dataclass
from enum import Enum
from typing import NoReturn


class FeatureIs(Enum):
    ON = "on"
    OFF = "off"
    COULDNT_CHECK = "couldn't check"


@dataclass(frozen=True)
class FeatureInForce:
    """The answer, and for couldn't check, why, in words that repeat no row."""

    answer: FeatureIs
    reason: str = ""

    def __post_init__(self) -> None:
        if type(self.answer) is not FeatureIs:
            raise ValueError("a feature is on, off, or couldn't check")
        if (self.answer is FeatureIs.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason, and only it does")

    def __bool__(self) -> NoReturn:
        raise TypeError("whether a feature is on has three answers; compare its `answer` with `is`")
