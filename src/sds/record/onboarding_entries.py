"""The entries of an onboarding's approval (HQ decision D-174; rules 7, 11, 31): the onboarding
proposed to the client, and the client's answer to it. Each is added through the member's record's
one path and never changed.

`OnboardingProposed` holds the member's footprint, what's missing, and each feature's readiness: the
content `sds.members_and_directives.onboarding_proposal` states. Its fingerprint is of that content,
and its name is the fingerprint, so the same proposal sent again by the same Warden adds nothing,
whenever it's sent, and a new proposal is a new entry. A proposal already kept is never proposed
last again: the one proposed last is the last one added. The Warden runs onboarding, so it's the
Warden's. Each feature's readiness is there once, and what's missing names only those features. One
written before a proposal said what it creates, what couldn't be read, and the onboarding it
replaces says none of the three. `take_over` is what a takeover of an existing app would take, or
None. One that takes over an app creates nothing, and takes over each of the footprint's databases.

`OnboardingAnswered` is the client's answer to one proposal: approve or refuse, with a reason if
they give one. Only a person at the client gives it (rules 7 and 31). Its name is the fingerprint
it answers, so a proposal has one answer, and a refusal is final for that fingerprint.
"""

from dataclasses import dataclass
from typing import Self

from sds.checks.result import Answer as CheckAnswer
from sds.identity_and_secrets.values import Fingerprint
from sds.members_and_directives.onboarding_proposal import (
    FeatureAnswer,
    FeatureMissing,
    FeatureUnread,
    ToCreate,
    content_of,
    creates_content,
    fingerprint_of_content,
    proposed_of,
    unread_content,
    unread_of,
)
from sds.members_and_directives.readiness import Missing, Readiness, ReadyFor, Unread
from sds.members_and_directives.take_over_proposed import TakeOver, take_over_content
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import FOOTPRINT_FIELDS, FootprintEntry, Onboarded


@dataclass(frozen=True, kw_only=True)
class OnboardingProposed(FootprintEntry):
    """`missing` is each missing item with its feature, and `readiness` each feature's answer, in
    the order the readiness checks give them. `creates` and `unread` are None for a proposal written
    before they were, and `replaces` for that and for one that replaces none."""

    by_whom = frozenset({ActorKind.WARDEN})

    missing: tuple[FeatureMissing, ...] = ()
    readiness: tuple[FeatureAnswer, ...] = ()
    creates: ToCreate | None = None
    unread: tuple[FeatureUnread, ...] | None = None
    replaces: Fingerprint | None = None
    take_over: TakeOver | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if not _pairs(self.missing, Missing):
            raise ValueError("an onboarding proposed holds what's missing, each with its feature")
        if not _pairs(self.readiness, CheckAnswer):
            raise ValueError("an onboarding proposed holds each feature's answer")
        features = [feature for feature, _ in self.readiness]
        if len(set(features)) != len(features):
            raise ValueError("an onboarding proposed gives each feature's readiness once")
        if not {feature for feature, _ in self.missing} <= set(features):
            raise ValueError("what's missing names only features whose readiness is given")
        self._check_creates()
        if self.unread is not None:
            if not _pairs(self.unread, Unread):
                raise ValueError("an onboarding proposed holds what's unread, with its feature")
            if not {feature for feature, _ in self.unread} <= set(features):
                raise ValueError("what's unread names only features whose readiness is given")
        if self.replaces is not None and type(self.replaces) is not Fingerprint:
            raise ValueError("an onboarding proposed names the one it replaces by its fingerprint")
        self._check_take_over()

    def _check_creates(self) -> None:
        if self.creates is None:
            return
        if type(self.creates) is not ToCreate:
            raise ValueError("an onboarding proposed holds what it creates, or nothing")
        if self.creates.app is not None and self.deploys is None:
            raise ValueError("an onboarding proposed creates an app only for one that deploys")
        names = [each.name for each in self.creates.databases]
        if len(set(names)) != len(names) or not set(names) <= set(self.databases):
            raise ValueError("an onboarding proposed creates the footprint's databases, each once")

    def _check_take_over(self) -> None:
        if self.take_over is None:
            return
        if type(self.take_over) is not TakeOver:
            raise ValueError("an onboarding proposed holds what it takes over, or nothing")
        if self.deploys is None:
            raise ValueError("an onboarding proposed takes over an app only for one that deploys")
        if self.creates is not None and (self.creates.app is not None or self.creates.databases):
            raise ValueError("an onboarding proposed that takes over an app creates nothing")
        if len(self.take_over.databases) != len(self.databases):
            raise ValueError("an onboarding proposed takes over each of the footprint's databases")

    @classmethod
    def of(
        cls,
        onboarded: Onboarded,
        readiness: Readiness,
        creates: ToCreate,
        replaces: Fingerprint | None,
        take_over: TakeOver | None = None,
    ) -> Self:
        """The proposal of `onboarded`'s footprint, with what the readiness checks found, what it
        creates, the proposal in force that it replaces, if any, and what it takes over, if
        anything, for its member, by its actor, at its time."""
        footprint = {name: getattr(onboarded, name) for name in FOOTPRINT_FIELDS}
        missing, answers = proposed_of(readiness)
        return cls(
            member=onboarded.member,
            by=onboarded.by,
            at=onboarded.at,
            missing=missing,
            readiness=answers,
            creates=creates,
            unread=unread_of(readiness),
            replaces=replaces,
            take_over=take_over,
            **footprint,
        )

    def content(self) -> dict[str, object]:
        """The stored content, as the record keeps it and the fingerprint covers it."""
        content = content_of(self.footprint(), self.missing, self.readiness)
        if self.creates is not None:
            content["creates"] = creates_content(self.creates)
        if self.unread is not None:
            content["unread"] = [unread_content(each) for each in self.unread]
        if self.replaces is not None:
            content["replaces"] = self.replaces.sha256
        if self.take_over is not None:
            content["take_over"] = take_over_content(self.take_over)
        return content

    @property
    def fingerprint(self) -> Fingerprint:
        return fingerprint_of_content(self.content())

    @property
    def name(self) -> str:
        return self.fingerprint.sha256


@dataclass(frozen=True, kw_only=True)
class OnboardingAnswered(MemberEntry):
    """The client's answer to the onboarding proposed whose fingerprint is `fingerprint`."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    fingerprint: Fingerprint
    answer: Answer
    reason: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.fingerprint) is not Fingerprint:
            raise ValueError("an onboarding's answer names the fingerprint it answers")
        if type(self.answer) is not Answer:
            raise ValueError("an onboarding's answer is approve or refuse")
        reason = self.reason
        if reason is not None and not (type(reason) is str and reason.strip()):
            raise ValueError("an onboarding's answer gives its reason as text, or none")

    @property
    def name(self) -> str:
        return self.fingerprint.sha256


def _pairs(given: object, second: type) -> bool:
    """Whether `given` is a tuple of (`ReadyFor`, `second`) pairs."""
    return type(given) is tuple and all(
        type(each) is tuple
        and len(each) == 2
        and type(each[0]) is ReadyFor
        and type(each[1]) is second
        for each in given
    )
