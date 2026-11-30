"""The stages and their order. A test holds the names to the list of areas."""

from enum import Enum


class Stage(Enum):
    INTAKE = "Intake"
    PROPOSE = "Propose"
    DECIDE = "Decide"
    MAKE = "Make"
    VERIFY = "Verify"
    RELEASE = "Release"
    WATCH_AND_REPORT = "Watch and report"


ORDER = tuple(Stage)
FIRST = ORDER[0]
LAST = ORDER[-1]


def following(stage: Stage) -> Stage:
    if stage is LAST:
        raise ValueError(f"no stage follows {stage.value}")
    return ORDER[ORDER.index(stage) + 1]
