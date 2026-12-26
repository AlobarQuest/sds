"""One entry of each kind, and of each kind of call, that one piece of work could hold.

And entries that one member could hold, one by each kind of actor.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Final
from zoneinfo import ZoneInfo

from sds.checks.result import Answer as CheckAnswer
from sds.identity_and_secrets.values import Fingerprint
from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import Migrations
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.members_and_directives.onboarding_proposal import (
    AppToCreate,
    DatabaseToCreate,
    ToCreate,
)
from sds.members_and_directives.readiness import (
    AddedBy,
    FeatureReadiness,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
)
from sds.members_and_directives.take_over_proposed import (
    BackupProof,
    OtherHost,
    StorageKind,
    TakenApp,
    TakenDatabase,
    TakenSource,
    TakenStorage,
    TakeOver,
    Unchecked,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.entries import (
    Accepted,
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    Answer,
    Answered,
    BrokenDown,
    Called,
    CameToTheWarden,
    Cancelled,
    CaseForTheWarden,
    Closed,
    DraftTried,
    Entry,
    Expired,
    Happened,
    Held,
    LaunchLeft,
    Lifted,
    Made,
    ModelSendStarted,
    ModelSent,
    Moved,
    NotAccepted,
    Outcome,
    Proposed,
    Reminded,
    Replied,
    Requested,
    Retried,
    SecretToRotate,
    StageLine,
    Stopped,
    Stuck,
    WhyLeft,
    WhyRotate,
)
from sds.orchestrator.exposures import Exposed, MarkedRotated, ToldOfExposure
from sds.orchestrator.stages import Stage
from sds.propose.advisory import Advisory
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import ProposalVersion, fingerprint
from sds.propose.refusals import Refusal
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.member_entries import MemberEntry, MemberName, Reported
from sds.record.member_parts import (
    AppAt,
    DirectiveChanged,
    DirectiveSet,
    HouseRuleSwitched,
    HowOnboarded,
    Onboarded,
    VersionLimitChanged,
    VersionLimitSet,
)
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed
from sds.record.record_backups import RecordBackedUp
from sds.record.works_deleted import WorkDeleted

INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")
MODULE = Actor(ActorKind.MODULE, "module-1")
MODEL = Actor(ActorKind.MODEL, "model-1")

NOON = datetime(2026, 1, 1, 12, 30, 15, 123456, UTC)
WEST = NOON.astimezone(timezone(timedelta(hours=-5)))
ODD = NOON.astimezone(timezone(timedelta(hours=5, minutes=45, seconds=7)))
# The commit before a merge, as a hold names it.
BEFORE = "7" * 40
# The second of the two times that the clock shows 01:30 on that day.
NAMED = datetime(2026, 11, 1, 1, 30, fold=1, tzinfo=ZoneInfo("America/New_York"))


# Every part filled, and every kind of item, so that each of its texts is screened.
VERSION = ProposalVersion(
    restatement='Add a page: "é", \U0001f600, \\, and a second\nline',
    what_would_change="a page and a link",
    may_touch=WhatItMayTouch(
        (
            (ItemKind.FILE_PATH, "app/pages/invoices.py"),
            (ItemKind.FILE_PATH, "app/menu.py"),
            (ItemKind.SETTING, "PAGE_SIZE"),
            (ItemKind.DATABASE, "app"),
        )
    ),
    client='a client: "é"',
    member="member-1, \U0001f600",
    what_the_client_sees="an invoices page",
    breaks_asked_for=("the old page goes",),
    follow_ups=("add a filter", "add a search"),
)
VERSION_2 = ProposalVersion(
    restatement="Add a page",
    what_would_change="a page",
    may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "app/pages/invoices.py"),)),
    client='a client: "é"',
    member="member-1, \U0001f600",
    what_the_client_sees="an invoices page",
)

# A module's, for work that came in because something happened. The kind's name is made up.
VERSION_WITH_A_KIND = replace(VERSION_2, kind="kind-made-up")
# A module's, for a dependency update. The dependency's name and versions are made up.
VERSION_WITH_A_DEPENDENCY = replace(
    VERSION_WITH_A_KIND, dependency=Dependency(name="dep-zq31", old="7.31.4-zq", new="8.0.0-zq")
)
# A module's, for house rule 7's patch. The ids and the range are made up.
VERSION_WITH_AN_ADVISORY = replace(
    VERSION_WITH_A_DEPENDENCY, advisory=Advisory(ids=("zq-41", "zq-42"), vulnerable="<8.0.0-zq")
)

# A statement only, so that each of its texts is screened. A commit and its base are 40 hex
# characters, checked when they're made, so they can't hold a secret's shape.
CANDIDATE = Candidate(
    statement=(
        (ItemKind.SETTING, 'PAGE_SIZE: "é", \U0001f600, \\, and a second\nline'),
        (ItemKind.DATABASE, "app"),
    )
)


def every_kind(work: str) -> tuple[Entry, ...]:
    """One of each kind. `Moved` is first, where the record's tests read it.

    The rest are in the order that the work could add them. In the flow, the request comes before
    the move, since it starts the work. A work starts with a request or with a reported fact
    (`Happened`) or with a secret to rotate (`SecretToRotate`), never two, and an exposure's notice
    with `Exposed`, which never moves, as the record's own backups never do; each is here so the
    record keeps one of each kind."""
    return (
        Moved(work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON),
        Requested(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=CLIENT,
            at=WEST,
            text='  a request: "é", \U0001f600, \\, and a second\nline\n',
            client='a client: "é"',
            member="member-1, \U0001f600",
        ),
        Happened(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=MODULE,
            at=ODD,
            client='a client: "é"',
            member="member-1, \U0001f600",
            fact='dependency update: "é", \U0001f600, \\, and a second\nline',
            kind="kind-made-up",
        ),
        SecretToRotate(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=MODULE,
            at=WEST,
            client='a client: "é"',
            secret="change_manager_credential",
            why=WhyRotate.PAST_ITS_AGE,
            fact="past its rotation age: \U0001f600",
            kind="kind-made-up",
        ),
        Exposed(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=MODULE,
            at=ODD,
            client='a client: "é"',
            secret="model_secret",
            fact="exposed: \U0001f600",
            member="member-1, \U0001f600",
        ),
        ToldOfExposure(
            work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON, number=2, warden=True
        ),
        MarkedRotated(work=work, stage=Stage.INTAKE, round=1, by=CLIENT, at=WEST),
        RecordBackedUp(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=INSTANCE,
            at=NOON,
            night=datetime(2026, 12, 15, 2, tzinfo=UTC),
            time=datetime(2026, 12, 15, 2, 0, 1, tzinfo=UTC),
            size=4096,
            sha256=Fingerprint("0123456789abcdef" * 4),
        ),
        WorkDeleted(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=WARDEN,
            at=ODD,
            deleted_at=NOON,
            entries=12,
        ),
        _line(work, Stage.INTAKE, Outcome.NOTHING_NEEDED),
        DraftTried(
            work=work,
            stage=Stage.PROPOSE,
            round=1,
            by=MODEL,
            at=ODD,
            number=1,
            cost=3,
            reason=Refusal.NOT_A_DRAFT,
        ),
        BrokenDown(
            work=work,
            stage=Stage.PROPOSE,
            round=1,
            by=MODEL,
            at=NOON,
            number=1,
            tasks=('a task: "é", \U0001f600, \\, and a second\nline', "another task"),
        ),
        Proposed(
            work=work, stage=Stage.PROPOSE, round=1, by=MODEL, at=NOON, number=1, version=VERSION
        ),
        Proposed(
            work=work, stage=Stage.PROPOSE, round=1, by=WARDEN, at=ODD, number=2, version=VERSION_2
        ),
        Proposed(
            work=work,
            stage=Stage.PROPOSE,
            round=1,
            by=MODULE,
            at=WEST,
            number=3,
            version=VERSION_WITH_A_KIND,
        ),
        StageLine(
            work=work,
            stage=Stage.PROPOSE,
            round=1,
            by=INSTANCE,
            at=WEST,
            outcome=Outcome.DONE,
            line='done: "é", \U0001f600, \\, and a second\nline',
            names=("app", "database"),
            facts=(("version", "1.0"), ("empty", "")),
        ),
        Answered(
            work=work,
            stage=Stage.DECIDE,
            round=1,
            by=CLIENT,
            at=WEST,
            number=1,
            fingerprint=fingerprint(VERSION),
            answer=Answer.REFUSE,
            reason='  not now: "é", \U0001f600, \\, and a second\nline\n',
        ),
        Answered(
            work=work,
            stage=Stage.DECIDE,
            round=1,
            by=CLIENT,
            at=NOON,
            number=2,
            fingerprint=fingerprint(VERSION_2),
            answer=Answer.APPROVE,
        ),
        Reminded(work=work, stage=Stage.DECIDE, round=2, by=INSTANCE, at=ODD, number=1),
        Expired(
            work=work,
            stage=Stage.DECIDE,
            round=2,
            by=INSTANCE,
            at=NAMED,
            number=1,
            fingerprint=fingerprint(VERSION),
        ),
        *_calls(work),
        ModelSendStarted(
            work=work,
            stage=Stage.MAKE,
            round=1,
            by=MODEL,
            at=ODD,
            call_name='a call: "é"',
            number=1,
            most_cost=9,
        ),
        ModelSent(
            work=work,
            stage=Stage.MAKE,
            round=1,
            by=MODEL,
            at=ODD,
            call_name='a call: "é"',
            number=1,
            cost=7,
        ),
        Made(work=work, stage=Stage.MAKE, round=1, by=MODULE, at=ODD, candidate=CANDIDATE),
        LaunchLeft(
            work=work, stage=Stage.MAKE, round=1, by=INSTANCE, at=WEST, why=WhyLeft.COULDNT_CHECK
        ),
        _line(work, Stage.VERIFY, Outcome.FAILED),
        Accepted(work=work, stage=Stage.RELEASE, round=2, by=CLIENT, at=NAMED),
        AcceptedByCheck(work=work, stage=Stage.RELEASE, round=2, by=INSTANCE, at=NAMED),
        AcceptedAsTheSameChange(
            work=work, stage=Stage.RELEASE, round=3, by=INSTANCE, at=WEST, matched_round=2
        ),
        NotAccepted(
            work=work,
            stage=Stage.RELEASE,
            round=3,
            by=CLIENT,
            at=WEST,
            reason='  not what we asked: "é", \U0001f600, \\, and a second\nline\n',
        ),
        CameToTheWarden(
            work=work,
            stage=Stage.PROPOSE,
            round=3,
            by=MODULE,
            at=ODD,
            case=CaseForTheWarden.NOT_OFFERED,
        ),
        Cancelled(
            work=work,
            stage=Stage.VERIFY,
            round=3,
            by=CLIENT,
            at=WEST,
            account='Verify had "é", \U0001f600, \\, and a second\nline',
        ),
        Closed(work=work, stage=Stage.PROPOSE, round=3, by=WARDEN, at=NAMED),
        *_stuck(work),
        *_stuck_at_make(work),
        *_stuck_at_watch(work),
        Held(work=work, stage=Stage.WATCH_AND_REPORT, round=3, by=INSTANCE, at=WEST, commit=BEFORE),
        # A hold with nothing rolled back, in a round of its own (D-154 addition 3).
        Held(work=work, stage=Stage.WATCH_AND_REPORT, round=4, by=INSTANCE, at=ODD, commit=None),
        Lifted(work=work, stage=Stage.WATCH_AND_REPORT, round=3, by=WARDEN, at=NAMED),
        *_stopped_after_the_end(work),
    )


def with_every_part(work: str, member: MemberName) -> tuple[Entry | MemberEntry, ...]:
    """The parts that no entry of `every_kind` or `about_member` holds, each filled in an entry
    here: a version with a dependency, an advisory, and a setting; a candidate with a commit; an ask
    of a person that passes on a reply; a footprint with migrations; an onboarding that creates an
    app and a database and replaces another; two that take over an app; and one refused with a
    reason. They're samples of what's written, not one work's story."""
    said = replied(work, "ask", Reply(CLIENT, "yes"))
    ask = PersonCall(
        name="ask again", ask="?", passes=(said.key,), of=ActorKind.PERSON_AT_THE_CLIENT
    )
    version = replace(
        VERSION,
        kind=VERSION_WITH_AN_ADVISORY.kind,
        dependency=VERSION_WITH_AN_ADVISORY.dependency,
        advisory=VERSION_WITH_AN_ADVISORY.advisory,
        settings=(SettingValue(name="PAGE_SIZE", value="50"),),
    )
    entry = replace(
        onboarded(member),
        databases=("database-resource-1",),
        migrations=Migrations("migrate", "app/migrations", ("database-resource-1",)),
    )
    proposed, approved = approval_of(entry)
    return (
        Proposed(
            work=work, stage=Stage.PROPOSE, round=9, by=MODULE, at=NOON, number=1, version=version
        ),
        called(work, ask),
        Made(
            work=work,
            stage=Stage.MAKE,
            round=9,
            by=MODULE,
            at=NOON,
            candidate=replace(CANDIDATE, commit="8" * 40, base=BEFORE),
        ),
        entry,
        proposed,
        onboarding_correction(member),
        *take_overs_proposed(member),
        replace(approved, answer=Answer.REFUSE, reason="not now"),
    )


def _stopped_after_the_end(work: str) -> tuple[Entry, ...]:
    """A stop at Watch and report under its number, as a stop after the Warden's retry lifted the
    first there is, and the Warden's retry that names it (D-153). Then the next stop there, and the
    Warden's second close, which holds Watch and report's account. A record checks only that the
    retry names a kept stop; whether the work had ended is `Place`'s to read."""
    at_watch = {"work": work, "stage": Stage.WATCH_AND_REPORT, "round": 3}
    return (
        Stopped(**at_watch, by=INSTANCE, at=ODD, reason="a reply was refused", number=2),
        Retried(**at_watch, by=WARDEN, at=NAMED, call_name="2"),
        Stopped(**at_watch, by=INSTANCE, at=WEST, reason="a reply was refused", number=3),
        Closed(
            **at_watch,
            by=WARDEN,
            at=NOON,
            account='Watch and report left "é", \U0001f600, \\, and a second\nline',
            ends_stop=3,
        ),
    )


def _stuck(work: str) -> tuple[Entry, ...]:
    """GitHub refused the merge (D-127): the merge's call, its reply, the stuck entry that names
    that reply, and the Warden's retry that names the stuck entry."""
    merge = ModuleCall(name="merge", ask="?", module="module-1")
    refusal = Reply(MODULE, 'refused: "é", \U0001f600, \\, and a second\nline')
    return (
        replace(called(work, merge), stage=Stage.RELEASE, round=3, at=WEST),
        replace(replied(work, merge.name, refusal), stage=Stage.RELEASE, round=3, at=WEST),
        Stuck(work=work, stage=Stage.RELEASE, round=3, by=INSTANCE, at=NAMED, call_name="merge"),
        Retried(work=work, stage=Stage.RELEASE, round=3, by=WARDEN, at=ODD, call_name="merge"),
    )


def _stuck_at_make(work: str) -> tuple[Entry, ...]:
    """The install at Make failed (D-165): the install's call, its reply, the stuck entry that names
    that reply, and the Warden's retry that names the stuck entry. Then the Warden's retry of work
    waiting at Make, which names the build's reply in round 1 (`_calls`)."""
    install = ModuleCall(name="install", ask="?", module="module-1")
    refusal = Reply(MODULE, 'failed: "é", \U0001f600, \\, and a second\nline')
    at_make = {"stage": Stage.MAKE, "round": 3}
    return (
        replace(called(work, install), **at_make, at=WEST),
        replace(replied(work, install.name, refusal), **at_make, at=WEST),
        Stuck(work=work, **at_make, by=INSTANCE, at=NAMED, call_name=install.name),
        Retried(work=work, **at_make, by=WARDEN, at=ODD, call_name=install.name),
        Retried(work=work, stage=Stage.MAKE, round=1, by=WARDEN, at=ODD, call_name="build"),
    )


def _stuck_at_watch(work: str) -> tuple[Entry, ...]:
    """The rollback's deploy after a failed health check was refused (D-154 addition 2, D-162): its
    call at Watch and report, its reply, the stuck entry that names that reply, and the Warden's
    retry that names the stuck entry. Then the retried rollback deploys, so the hold follows."""
    deploy = ModuleCall(name="roll back", ask="?", module="module-1")
    refusal = Reply(MODULE, 'refused: "é", \U0001f600, \\, and a second\nline')
    at_watch = {"stage": Stage.WATCH_AND_REPORT, "round": 3}
    return (
        replace(called(work, deploy), **at_watch, at=ODD),
        replace(replied(work, deploy.name, refusal), **at_watch, at=ODD),
        Stuck(work=work, **at_watch, by=INSTANCE, at=WEST, call_name=deploy.name),
        Retried(work=work, **at_watch, by=WARDEN, at=NAMED, call_name=deploy.name),
    )


def _line(work: str, stage: Stage, outcome: Outcome) -> StageLine:
    return StageLine(
        work=work, stage=stage, round=1, by=INSTANCE, at=NOON, outcome=outcome, line=outcome.value
    )


def _calls(work: str) -> tuple[Entry, ...]:
    ask = PersonCall(name="ask", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)
    asked = called(work, ask)
    said = replied(work, ask.name, Reply(CLIENT, "yes"))
    write = ModelCall(name="write", ask="?", passes=(said.key,))
    build = ModuleCall(
        name="build",
        ask="?",
        module="module-1",
        may_act_on=("app", "database"),
        may_delete=("database",),
    )
    made = Reply(MODULE, "", acted_on=("app", "database"), deleted=("database",), cost=0)
    by_hand = ModuleCall(name="by hand", ask="?", passes=(said.key,), module="module-2")
    return (
        asked,
        said,
        called(work, write),
        # A model's words are kept as they are, whatever text they hold.
        replied(work, write.name, Reply(MODEL, "words \x00 \ud800 {}", cost=2**70)),
        called(work, build),
        replied(work, build.name, made),
        called(work, by_hand, "module-2"),
        replied(work, by_hand.name, Reply(WARDEN, "by hand"), "module-2"),
    )


def called(
    work: str, call: PersonCall | ModelCall | ModuleCall, stands_in_for: str | None = None
) -> Called:
    return Called(
        work=work,
        stage=Stage.MAKE,
        round=1,
        by=INSTANCE,
        at=NOON,
        call=call,
        stands_in_for=stands_in_for,
    )


def replied(work: str, call_name: str, reply: Reply, stood_in_for: str | None = None) -> Replied:
    return Replied(
        work=work,
        stage=Stage.MAKE,
        round=1,
        by=reply.by,
        at=NOON,
        call_name=call_name,
        reply=reply,
        stood_in_for=stood_in_for,
    )


def about_member(member: MemberName) -> tuple[MemberEntry, ...]:
    """An entry of each kind about a member: the facts `reported_about` gives, the onboarding
    proposed and the client's approval of it, onboarding's entry, a directive, a version limit, a
    change to each, the limit's removal, and house rule 4 turned off."""
    return (
        *reported_about(member),
        *onboarding_approved(member),
        onboarded(member),
        DirectiveSet(member=member, kind=WITHIN_ITS_MAJOR_VERSION.name, by=CLIENT, at=ODD),
        VersionLimitSet(member=member, dependency="left-pad", below="2.0.0", by=CLIENT, at=WEST),
        DirectiveChanged(
            member=member,
            kind=WITHIN_ITS_MAJOR_VERSION.name,
            number=2,
            on=False,
            by=CLIENT,
            at=NAMED,
        ),
        _limit_changed(member, 2, "3.0.0"),
        _limit_changed(member, 3, None),
        HouseRuleSwitched(
            member=member,
            rule=4,
            number=1,
            on=False,
            reason="the app is down by design this week",
            by=WARDEN,
            at=NOON,
        ),
    )


def _limit_changed(member: MemberName, number: int, below: str | None) -> VersionLimitChanged:
    return VersionLimitChanged(
        member=member, dependency="left-pad", number=number, below=below, by=CLIENT, at=ODD
    )


def reported_about(member: MemberName) -> tuple[Reported, ...]:
    """In the order that they could be reported. The first two are one fact on two nights. The
    last has a kind, so a module reports it."""
    return (
        _reported(member, "backup 2026-01-01", "a backup ran", MODULE, NOON),
        _reported(member, "backup 2026-01-02", "a backup ran", MODULE, WEST),
        _reported(
            member,
            "dependency update 7",
            'a dependency update is open: "é", \U0001f600, \\, and a second\nline',
            INSTANCE,
            ODD,
        ),
        _reported(member, "by hand", "the Warden ran it", WARDEN, NAMED),
        _reported(member, "asked", "the client said so", CLIENT, NOON),
        # A model's words are kept as they are, whatever text they hold.
        _reported(member, "read", "words \x00 \ud800 {}", MODEL, NOON),
        # Its kind and values are made up. It's given out of order; it's held in its names' order.
        Reported(
            member=member,
            fact="dependency update 8",
            happened="a dependency update is open",
            by=MODULE,
            at=WEST,
            kind="kind-of-fact-made-up",
            values=(("to", '2.0: "é", \U0001f600, \\, and a second\nline'), ("from", "1.9")),
        ),
    )


def onboarded(member: MemberName) -> Onboarded:
    """Onboarding's entry, by the command, for an npm member whose app deploys, with Update on."""
    return Onboarded(
        member=member,
        by=WARDEN,
        at=NOON,
        how=HowOnboarded.BY_THE_COMMAND,
        features=(ReadyFor.UPDATE,),
        owner="example-owner",
        repository="example-app",
        resource="repository-resource-1",
        npm=True,
        commands=("test", "build"),
        deploys=AppAt(
            app="app-resource-1",
            running_commit_host="app.example.test",
            running_commit_path="/commit",
            health_host="app.example.test",
            health_path="/health",
        ),
    )


READINESS: Final = Readiness(
    (
        FeatureReadiness(ReadyFor.UPDATE, CheckAnswer.PASSED),
        FeatureReadiness(
            ReadyFor.DEPLOY,
            CheckAnswer.FAILED,
            missing=(Missing("a health address", AddedBy.OUTSIDE_SDS),),
        ),
        FeatureReadiness(
            ReadyFor.BACKUPS,
            CheckAnswer.COULDNT_CHECK,
            unread=(Unread("the landlord's list", "the landlord didn't answer"),),
        ),
    )
)
"""What the readiness checks found for the sample onboarding: Update passed, Deploy is missing
its health address, and Backups couldn't be checked."""


def onboarding_proposed(member: MemberName) -> OnboardingProposed:
    """The onboarding of `onboarded`'s footprint, proposed."""
    return approval_of(onboarded(member))[0]


def onboarding_correction(member: MemberName) -> OnboardingProposed:
    """An onboarding proposed that creates an app and a database, and replaces
    `onboarding_proposed`."""
    entry = replace(onboarded(member), databases=("database-resource-1",))
    creates = ToCreate(
        app=AppToCreate(branch="main", port=3000, cpu_millicores=500, memory_mib=256),
        databases=(
            DatabaseToCreate(name="database-resource-1", cpu_millicores=250, memory_mib=512),
        ),
    )
    replaces = onboarding_proposed(member).fingerprint
    return OnboardingProposed.of(entry, READINESS, creates, replaces)


def onboarding_approved(member: MemberName) -> tuple[OnboardingProposed, OnboardingAnswered]:
    """`onboarding_proposed`, and the client's approval of it."""
    return approval_of(onboarded(member))


def take_overs_proposed(member: MemberName) -> tuple[OnboardingProposed, OnboardingProposed]:
    """Two onboardings proposed that take over an app that already runs: one whose parts were all
    read, and one with each part that can be unchecked."""
    entry = replace(onboarded(member), databases=("database-resource-1",))
    unchecked = Unchecked("the hosting answered 502")
    database = TakenDatabase(
        uuid="database-uuid-1",
        engine="PostgreSQL",
        version="16.4",
        backup=BackupProof(CheckAnswer.PASSED, ""),
    )
    volume = TakenStorage(
        kind=StorageKind.VOLUME, name="uploads", mount_path="/app/uploads", host_path=None
    )
    file = TakenStorage(
        kind=StorageKind.FILE, name="", mount_path="/app/app.conf", host_path="/data/app.conf"
    )
    whole = TakeOver(
        app=TakenApp(uuid="app-uuid-1", name="Example shop"),
        source=TakenSource(repository="example-owner/example-app", branch="main"),
        domains=("https://app.example.test",),
        settings=("CACHE_URL", "DATABASE_URL", "OLD_DB_HOST"),
        other_database_hosts=(OtherHost(host="cache.example.test", settings=("CACHE_URL",)),),
        settings_whose_host_couldnt_be_checked=("OLD_DB_HOST",),
        storage=(volume, file),
        databases=(database,),
        list_fingerprint=Fingerprint("ab" * 32),
    )
    why = "the database couldn't be read, so it isn't backed up"
    unproven = BackupProof(CheckAnswer.COULDNT_CHECK, why)
    unread = replace(
        whole,
        app=replace(whole.app, name=unchecked),
        source=unchecked,
        domains=unchecked,
        settings=unchecked,
        other_database_hosts=(),
        settings_whose_host_couldnt_be_checked=(),
        storage=unchecked,
        databases=(replace(database, version=unchecked, backup=unproven),),
    )
    nothing = ToCreate(app=None, databases=())
    return (
        OnboardingProposed.of(entry, READINESS, nothing, None, whole),
        OnboardingProposed.of(entry, READINESS, nothing, None, unread),
    )


def approval_of(entry: Onboarded) -> tuple[OnboardingProposed, OnboardingAnswered]:
    """The onboarding of `entry`'s footprint, proposed, and the client's approval of it, after which
    the record adds `entry`. Its health address is missing, for the Warden to add outside SDS, and
    its databases' backups couldn't be checked. It creates nothing."""
    proposed = OnboardingProposed.of(
        entry, READINESS, ToCreate(app=None, databases=()), replaces=None
    )
    answered = OnboardingAnswered(
        member=entry.member,
        by=CLIENT,
        at=WEST,
        fingerprint=proposed.fingerprint,
        answer=Answer.APPROVE,
    )
    return proposed, answered


def _reported(member: MemberName, fact: str, happened: str, by: Actor, at: datetime) -> Reported:
    return Reported(member=member, fact=fact, happened=happened, by=by, at=at)
