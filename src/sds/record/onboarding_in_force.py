"""Which of a member's onboardings is in force, for every reader of its footprint and features
(rules 7, 28, and 31).

The first onboarding is in force from onboarding's entry, `Onboarded`. A later one, a correction, is
in force from a fact the Warden reports once the client has approved it and what it creates is
created: a `Reported` whose name is `IN_FORCE` and the proposal's fingerprint. The one in force is
the last of these. So a proposal alone changes nothing, nor does a refusal, nor an approval whose
creates aren't done. A correction's footprint is its proposal's, which is what the client approved,
and its features on are `features_once_created`.

A member has one `Onboarded`, and the last release reads no second one by another name. It reads a
fact by any name, and the member as it was first onboarded. So a correction needs no new field and
no new kind of entry.

`sds.record.onboarding_approval` is what refuses either entry before the client's approval.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from sds.members_and_directives.onboarding_proposal import (
    databases_not_ready,
    features_on,
    missing_content,
)
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    APP_ITEM,
    AddedBy,
    ReadyFor,
    database_item,
)
from sds.members_and_directives.take_over_proposed import TakeOver
from sds.orchestrator.actors import Actor
from sds.record.member_entries import MemberEntry, Reported
from sds.record.member_parts import FOOTPRINT_FIELDS, FootprintEntry, HowOnboarded, Onboarded
from sds.record.onboarding_entries import OnboardingProposed

IN_FORCE: Final = "onboarding in force: "
HAPPENED: Final = "a corrected onboarding the client approved is in force"


@dataclass(frozen=True, order=True)
class Taken:
    """An app or a database a takeover takes: the landlord's name for it, and its uuid at the
    hosting."""

    name: str
    uuid: str


@dataclass(frozen=True)
class InForce:
    """An onboarding that came in force: as onboarding's entry gives it, and the proposal the client
    approved, or None for one done by hand before there were proposals."""

    onboarded: Onboarded
    proposed: OnboardingProposed | None

    @property
    def off(self) -> tuple[ReadyFor, ...]:
        """The features off for the member. A member onboarded by hand was never asked, so none is
        off: it keeps running what its footprint holds until a correction is in force."""
        if self.onboarded.how is HowOnboarded.BY_HAND:
            return ()
        return tuple(each for each in ReadyFor if each not in self.onboarded.features)

    @property
    def databases_not_ready(self) -> tuple[str, ...]:
        """The footprint's databases that house rule 5 doesn't back up, by the approved proposal;
        none for a member onboarded by hand."""
        if self.onboarded.how is HowOnboarded.BY_HAND or self.proposed is None:
            return ()
        missing = [missing_content(each) for each in self.proposed.missing]
        return databases_not_ready(self.onboarded.databases, missing)

    @property
    def not_deployed_yet(self) -> bool:
        """Whether the approved proposal's checks found nothing to read at the app's addresses,
        since the app onboarding creates wasn't deployed yet."""
        lacks = () if self.proposed is None else self.proposed.missing
        return any(item.what == ADDRESSES_ITEM for _, item in lacks)


def correction_in_force(proposed: OnboardingProposed, by: Actor, at: datetime) -> Reported:
    """The fact that puts the correction `proposed` in force."""
    return Reported(
        member=proposed.member, by=by, at=at, fact=IN_FORCE + proposed.name, happened=HAPPENED
    )


def is_a_correction(entry: MemberEntry) -> bool:
    return type(entry) is Reported and entry.fact.startswith(IN_FORCE)


def came_in_force(entries: Sequence[MemberEntry]) -> tuple[InForce, ...]:
    """Each onboarding that came in force, in order. Raises `LookupError` for a correction whose
    proposal isn't there, which the record never adds."""
    came: list[InForce] = []
    proposals: dict[str, OnboardingProposed] = {}
    last = None
    for entry in entries:
        if type(entry) is OnboardingProposed:
            proposals[entry.name] = last = entry
        elif type(entry) is Onboarded:
            came.append(InForce(entry, last))
        elif is_a_correction(entry):
            proposed = proposals[entry.name.removeprefix(IN_FORCE)]
            came.append(InForce(_onboarded(proposed, entry), proposed))
    return tuple(came)


def in_force(entries: Sequence[MemberEntry]) -> InForce | None:
    """The onboarding in force, or None for a member that isn't onboarded."""
    came = came_in_force(entries)
    return came[-1] if came else None


def created_by(proposed: OnboardingProposed) -> frozenset[str]:
    """The landlord's names of the app and databases `proposed` says onboarding creates."""
    items = {item.what for _, item in proposed.missing if item.added_by is AddedBy.ONBOARDING}
    databases = {name for name in proposed.databases if database_item(name) in items}
    app = set() if proposed.deploys is None or APP_ITEM not in items else {proposed.deploys.app}
    return frozenset(databases | app)


def taken_over_by(proposed: OnboardingProposed) -> tuple[Taken, ...]:
    """The app `proposed` takes over, and then each of its databases; none when it takes nothing
    over. They aren't among what it creates."""
    if proposed.take_over is None:
        return ()
    return taken_over(proposed, proposed.take_over)


def taken_over(footprint: FootprintEntry, take_over: TakeOver) -> tuple[Taken, ...]:
    """The app `take_over` takes, and then each of its databases, by the names `footprint` gives
    them: its databases are in the footprint's order."""
    if footprint.deploys is None:
        raise ValueError("a takeover takes over an app, and the footprint names none")
    uuids = [each.uuid for each in take_over.databases]
    databases = [Taken(*each) for each in zip(footprint.databases, uuids, strict=True)]
    return (Taken(footprint.deploys.app, take_over.app.uuid), *databases)


def features_once_created(proposed: OnboardingProposed) -> tuple[ReadyFor, ...]:
    """The features on once what `proposed` creates is created, as the client's page shows them
    (`onboarding_proposal.features_on`)."""
    return features_on(proposed.content())


def _onboarded(proposed: OnboardingProposed, entry: MemberEntry) -> Onboarded:
    """The correction as onboarding's entry gives an onboarding, by who put it in force."""
    return Onboarded(
        member=proposed.member,
        by=entry.by,
        at=entry.at,
        how=HowOnboarded.BY_THE_COMMAND,
        features=features_once_created(proposed),
        **{name: getattr(proposed, name) for name in FOOTPRINT_FIELDS},
    )
