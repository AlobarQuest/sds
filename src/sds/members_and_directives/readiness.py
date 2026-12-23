"""What onboarding's readiness checks find for one member (D-174): for each feature checked, passed,
failed, or couldn't check (build quality 2), what's missing and who adds it, and what couldn't be
read and why.

Which features are on for the member is worked out from the proposal these make
(`onboarding_proposal.features_on`). Each missing item is added by onboarding, which creates the
member's app and database, or outside SDS. A feature's answer agrees with what it lists: passed
lists nothing; failed lists at least one missing item; couldn't check lists at least one thing it
couldn't read, and may list missing items too, such as an app onboarding creates, whose addresses
can't be read until it does. `readiness_checks` runs the checks.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.result import Answer


class ReadyFor(Enum):
    """The four features whose readiness onboarding checks, in the order it reports them."""

    UPDATE = "Update"
    DEPLOY = "Deploy"
    BACKUPS = "Backups"
    MIGRATIONS = "Migrations"


class AddedBy(Enum):
    ONBOARDING = "onboarding creates it"
    OUTSIDE_SDS = "added outside SDS"


APP_ITEM: Final = "the member's app"
# What Deploy lists for an app onboarding created, or will, that isn't deployed yet, when nothing
# else keeps Deploy from passing: `onboarding_proposal.features_on` reads it.
ADDRESSES_ITEM: Final = (
    "the app's addresses, where its running commit, health, and HTTPS are read once it's deployed"
)
TAKING_IT_OVER: Final = "taking it over is the Warden's decision (D-174)"


def database_item(name: str) -> str:
    """What's missing for a database onboarding creates, by the landlord's name for it."""
    return f"the database {name}"


def existing_item(what: str) -> str:
    """What's missing for an app or database that exists, which onboarding doesn't create or take
    over (D-174)."""
    return f"{what}, which exists: {TAKING_IT_OVER}"


@dataclass(frozen=True)
class Missing:
    """One thing a member lacks for a feature, in SDS's words, and who adds it."""

    what: str
    added_by: AddedBy

    def __post_init__(self) -> None:
        if not (type(self.what) is str and self.what.strip()) or type(self.added_by) is not AddedBy:
            raise ValueError("what's missing says what it is and who adds it")


@dataclass(frozen=True)
class Unread:
    """What a check couldn't read, and why, in words that never repeat a reply's body or a
    secret. `status` is GitHub's HTTP status, where GitHub answered with one; else None."""

    what: str
    reason: str
    status: int | None = None


@dataclass(frozen=True)
class FeatureReadiness:
    feature: ReadyFor
    answer: Answer
    missing: tuple[Missing, ...] = ()
    unread: tuple[Unread, ...] = ()

    def __post_init__(self) -> None:
        if type(self.feature) is not ReadyFor or type(self.answer) is not Answer:
            raise ValueError("a feature's readiness names the feature and its answer")
        if self.answer is Answer.PASSED and (self.missing or self.unread):
            raise ValueError("a feature that passed lists nothing missing or unread")
        if self.answer is Answer.FAILED and not self.missing:
            raise ValueError("a feature that failed lists what's missing")
        if self.answer is Answer.COULDNT_CHECK and not self.unread:
            raise ValueError("a feature that couldn't be checked lists what couldn't be read")

    def __bool__(self) -> NoReturn:
        raise TypeError("a feature's readiness has three answers; compare its `answer` with `is`")


@dataclass(frozen=True)
class Readiness:
    """Each feature checked for the member, in `ReadyFor`'s order. A feature not checked, such as
    Deploy for an app that doesn't deploy, isn't listed."""

    features: tuple[FeatureReadiness, ...]

    @property
    def missing(self) -> tuple[Missing, ...]:
        """Every missing item, each once, in the order the features list them."""
        return tuple(dict.fromkeys(item for each in self.features for item in each.missing))
