"""A made-up member's onboarding, its record as onboarding leaves it at each step: for an app that
onboarding creates, and for one that already runs and is taken over. Every name and value here is
made up."""

from dataclasses import dataclass, field, replace
from datetime import timedelta

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.instance.onboarding_judged import where_it_stands
from sds.members_and_directives.kinds_of_change import BACKUP, WITHIN_ITS_MAJOR_VERSION
from sds.members_and_directives.onboarding_proposal import AppToCreate, DatabaseToCreate, ToCreate
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    APP_ITEM,
    AddedBy,
    FeatureReadiness,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
    database_item,
)
from sds.members_and_directives.readiness_checks import NOT_YET
from sds.orchestrator.entries import Answer, Happened, Held, Moved, Outcome, Proposed, StageLine
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from sds.record.member_entries import MemberName
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed
from sds.record.onboarding_in_force import features_once_created
from sds.record.samples import (
    BEFORE,
    CLIENT,
    INSTANCE,
    MODULE,
    NOON,
    VERSION_WITH_A_DEPENDENCY,
    WARDEN,
    onboarded,
    take_overs_proposed,
)
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

DATABASE = "database-resource-1"
CREATES = ToCreate(
    app=AppToCreate(branch="main", port=3000, cpu_millicores=500, memory_mib=256),
    databases=(DatabaseToCreate(name=DATABASE, cpu_millicores=250, memory_mib=256),),
)
NOTHING = ToCreate(app=None, databases=())
PASSED = CheckAnswer.PASSED
LACKED = "a made-up required check"


def once_created(feature, *items):
    """A feature's readiness while onboarding hasn't created `items` yet."""
    missing = tuple(Missing(item, AddedBy.ONBOARDING) for item in items)
    unread = (Unread("a made-up address", NOT_YET),)
    return FeatureReadiness(feature, CheckAnswer.COULDNT_CHECK, missing, unread)


def lacks(feature, item=LACKED):
    missing = (Missing(item, AddedBy.OUTSIDE_SDS),)
    return FeatureReadiness(feature, CheckAnswer.FAILED, missing)


@dataclass
class TheMember:
    """One member and its records, with a stop the test sets. `takes_over` is whether the app runs
    already."""

    client: str = "client-a"
    takes_over: bool = False
    member_record: InMemoryMemberRecord = field(default_factory=InMemoryMemberRecord)
    record: InMemoryRecord = field(default_factory=InMemoryRecord)
    switch: Switch = Switch.CLEAR
    not_backed_up: tuple[str, ...] = ()
    minutes: int = 0

    @property
    def name(self):
        return MemberName(client=self.client, name="testclient-member")

    @property
    def stop(self):
        return self

    def ask(self, stage):
        """As the Warden's stop answers."""
        return self.switch

    @property
    def proposed(self):
        """The onboarding proposed last."""
        return [e for e in self.member_record.kept if type(e) is OnboardingProposed][-1]

    def _now(self):
        self.minutes += 1
        return NOON + timedelta(minutes=self.minutes)

    def readiness(self, *changed):
        """Every feature ready, or once onboarding has created it, but for those `changed`."""
        ready = {each: FeatureReadiness(each, PASSED) for each in ReadyFor}
        if not self.takes_over:
            ready[ReadyFor.DEPLOY] = once_created(ReadyFor.DEPLOY, APP_ITEM, ADDRESSES_ITEM)
            ready[ReadyFor.BACKUPS] = once_created(ReadyFor.BACKUPS, database_item(DATABASE))
        del ready[ReadyFor.MIGRATIONS]
        ready |= {each.feature: each for each in changed}
        return Readiness(tuple(ready.values()))

    def proposes(self, *changed, databases=(DATABASE,), replaces=None, **footprint):
        """`sds-onboard`'s first run."""
        entry = replace(
            onboarded(self.name), databases=databases, by=WARDEN, at=self._now(), **footprint
        )
        take_over = take_overs_proposed(self.name)[0].take_over if self.takes_over else None
        creates = NOTHING if self.takes_over or not databases else CREATES
        readiness = self.readiness(*changed)
        self.member_record.add(
            OnboardingProposed.of(entry, readiness, creates, replaces, take_over)
        )

    def answers(self, answer=Answer.APPROVE):
        self.member_record.add(
            OnboardingAnswered(
                member=self.name,
                by=CLIENT,
                at=self._now(),
                fingerprint=self.proposed.fingerprint,
                answer=answer,
            )
        )

    def comes_in_force(self):
        """`sds-onboard`'s run after the client approved."""
        its = self.proposed
        self.member_record.add(
            replace(
                onboarded(self.name),
                at=self._now(),
                databases=its.databases,
                npm=its.npm,
                features=features_once_created(its),
            )
        )

    def adds(self, work, kind, *, version=None, release=Outcome.DONE, held=False, member=None):
        """A work that went through Release to its end, or was held there."""
        at = {"work": work, "round": 1, "at": self._now()}
        member = member or self.name
        entries = [
            Happened(
                **at,
                stage=Stage.INTAKE,
                by=MODULE,
                client=member.client,
                member=member.name,
                fact=f"the fact of {work}",
                kind=kind.name,
            ),
            Moved(**at, stage=Stage.RELEASE, by=INSTANCE),
            StageLine(**at, stage=Stage.RELEASE, by=INSTANCE, outcome=release, line="made up"),
            Moved(**at, stage=Stage.WATCH_AND_REPORT, by=INSTANCE),
        ]
        if version is not None:
            entries.insert(
                1, Proposed(**at, stage=Stage.PROPOSE, by=MODULE, number=1, version=version)
            )
        if held:
            entries.append(Held(**at, stage=Stage.WATCH_AND_REPORT, by=INSTANCE, commit=BEFORE))
        else:
            watched = {"stage": Stage.WATCH_AND_REPORT, "outcome": Outcome.DONE}
            entries.append(StageLine(**at, **watched, by=INSTANCE, line="made up"))
        # Put there as the record gives them back, whatever led to each.
        self.record.kept.extend(entries)

    def is_backed_up(self, **changed):
        self.adds("backup-1", BACKUP, **changed)

    def is_updated(self, **changed):
        self.adds(
            "update-1", WITHIN_ITS_MAJOR_VERSION, version=VERSION_WITH_A_DEPENDENCY, **changed
        )

    def shown(self):
        return where_it_stands(self, self.name, self.not_backed_up)

    def stands(self):
        """How each part stands, by its name."""
        return {part.value: each.stands.value for part, each in self.shown().parts.items()}

    def why(self, part):
        return self.shown().parts[part].why


@pytest.fixture
def member():
    return TheMember()


@pytest.fixture
def taken():
    """A member whose app already runs."""
    return TheMember(takes_over=True)


def onboard(member):
    """The member, onboarded."""
    member.proposes()
    member.answers()
    member.comes_in_force()
    return member
