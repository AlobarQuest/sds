"""The entries of an onboarding's approval (HQ decision D-174; rules 7, 11, 31): the onboarding
proposed to the client, and the client's answer to it. Each is added through the member's record's
one path and never changed.

`OnboardingProposed` holds the member's footprint, what's missing, and each feature's readiness: the
content `sds.members_and_directives.onboarding_proposal` states. Its fingerprint is of that content,
and its name is the fingerprint, so the same proposal sent again by the same Warden adds nothing,
whenever it's sent, and a new proposal is a new entry. A proposal already kept is never proposed
last again: the one proposed last is the last one added. The Warden runs onboarding, so it's the
Warden's. Each feature's readiness is there once, and what's missing names only those features.

`OnboardingAnswered` is the client's answer to one proposal: approve or refuse, with a reason if
they give one. Only a person at the client gives it (rules 7 and 31). Its name is the fingerprint
it answers, so a proposal has one answer, and a refusal is final for that fingerprint.
"""

from dataclasses import dataclass
from typing import Self

from sds.identity_and_secrets.values import Fingerprint
from sds.members_and_directives.onboarding_proposal import (
    Missing,
    Readiness,
    fingerprint_of_content,
)
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import FOOTPRINT_FIELDS, FootprintEntry, Onboarded


@dataclass(frozen=True, kw_only=True)
class OnboardingProposed(FootprintEntry):
    """`missing` and `readiness` are in the order onboarding gives them."""

    by_whom = frozenset({ActorKind.WARDEN})

    missing: tuple[Missing, ...] = ()
    readiness: tuple[Readiness, ...] = ()

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.missing) is not tuple or any(type(m) is not Missing for m in self.missing):
            raise ValueError("an onboarding proposed holds what's missing as a tuple")
        ready = self.readiness
        if type(ready) is not tuple or any(type(each) is not Readiness for each in ready):
            raise ValueError("an onboarding proposed holds each feature's readiness as a tuple")
        features = [each.feature for each in ready]
        if len(set(features)) != len(features):
            raise ValueError("an onboarding proposed gives each feature's readiness once")
        if not {each.feature for each in self.missing} <= set(features):
            raise ValueError("what's missing names only features whose readiness is given")

    @classmethod
    def of(
        cls,
        onboarded: Onboarded,
        *,
        missing: tuple[Missing, ...],
        readiness: tuple[Readiness, ...],
    ) -> Self:
        """The proposal of `onboarded`'s footprint, for its member, by its actor, at its time."""
        footprint = {name: getattr(onboarded, name) for name in FOOTPRINT_FIELDS}
        return cls(
            member=onboarded.member,
            by=onboarded.by,
            at=onboarded.at,
            missing=missing,
            readiness=readiness,
            **footprint,
        )

    def content(self) -> dict[str, object]:
        """The stored content, as the record keeps it and the fingerprint covers it."""
        return {
            "footprint": self.footprint(),
            "missing": [each.content() for each in self.missing],
            "readiness": [each.content() for each in self.readiness],
        }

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
