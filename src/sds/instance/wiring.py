"""The wiring: one instance's parts, built from its checked settings and its outside parts.

`wire` builds the seven stages, the stations, the budget, the time limits, and the orchestrator from
the settings `read_the_instances_settings` gave (rule 20), and joins the work alarm, the npm
reporter, house rule 4's lane (`restart_lane`), house rule 5's (`backup_lane`), house rule 2's
(`rotation_lane`), the lane that raises an exposed credential SDS can't rotate (`exposure_lane`),
the lane that raises an exposed secret SDS is rotating (`ExposedRotationsLane`),
the lane that tracks the age of the client's own secrets (`client_ages_lane`), the lane that puts
Change Manager's credential back (`credential_lane`), and the lane that has the instance's own
record backed up (`record_backup_lane`). What the instance reaches outside itself, and what needs a
secret to reach, comes in as `Outside`: the record, and its database opened as the running part, the
client's members and what's known of them, the Warden's stop, the person who stands in for a module
that isn't joined, the alert sender, the outbound guard, the landlord caller and its restart and
backup callers, and the members' repositories.

The model station is Propose's draft station (`sds.propose.draft_station`), which takes Propose's
draft call and gives every other model call to Make's model loop (`sds.make.model_loop`). Both are
over the adapter `Outside` gives, replying as the model the settings name; both read and add to the
record of work, the draft station for the draft's tries, the loop for each send's cost. The budget's
cost is counted as that adapter counts it, and Make's stage holds the conveyor's budget
(`the_budget`).

`Wired` holds Change Manager's credential, the one object the web application checks a call
against, so a rotation can relist that same object. The secret store station is joined to house
rule 2's rotation of Change Manager's credential (`rotation`), which reads, writes, and keeps its
temporaries in SDS's own project for the client through `Outside`'s store, writer, and
temporaries, places the new value in Change Manager's container through the landlord caller's place
ask, reads Change Manager's health at the host its setting names, asks Change Manager there whether
the instance takes the value it holds (`sds.instance.change_manager_check`), and asks that same
credential whether a value opens the instance's paths. The lane that puts the credential back shares
one `PlacingTurn` with the rotation's switch, so the two never place at once.

`module_stations` is the one place a module's station is registered, keyed by its module's name. A
call to a module that isn't there goes to the person (`Stations.stands_in_for`). Only the secret
store station is handed the landlord caller (D-130, rule 26), and the lane that puts Change
Manager's credential back is handed its place ask alone: the GitHub and toolchain stations are
handed the secret store station, and ask it for a GitHub token, or a launch's files read out, and
get back only that. They're built for each call's member (`sds.instance.member_stations`).

`wire` builds the one `Background` that runs work off the runner's loop
(`sds.instance.off_the_loop`) and puts it in front of everything the loop would otherwise wait on
outside the instance: the model station, each module's station that reaches outside, each reporter
that does, and the runner's and the alarm's sends, which go through one `AlertBook`
(`sds.instance.alert_book`). Each lane is timed inside that, for `RunnerHealth`
(`sds.instance.runner_health`). Only the model loop's read of an attempt and
house rule 5's lane, which reach nothing but the record, run on the loop.
"""

import time
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from typing import Protocol, cast

from sqlalchemy import Engine

from sds.change_manager.sign_in_parts import LIVE_PATH
from sds.checks.result import Answer
from sds.decide.stage import DecideStage
from sds.decide.whats_known import ReadsWhatsKnown
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL, RECORD_PASSWORD
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_role_password import RolePasswordAnswer
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placing_turn import PlacingTurn, SwitchInTurn
from sds.identity_and_secrets.put_back import PutBack
from sds.identity_and_secrets.record_rotation import RecordRotation
from sds.identity_and_secrets.rotation import Rotation
from sds.identity_and_secrets.rotation_listing import ListingInTurn
from sds.identity_and_secrets.rotations import Rotations
from sds.identity_and_secrets.secret_ages import ReadsAges
from sds.identity_and_secrets.store import SecretStore, SecretWriter, TemporarySecrets
from sds.identity_and_secrets.values import SecretValue
from sds.instance.alarm import Alarm, SendsAlerts
from sds.instance.alert_book import ALERT_AGAIN_AFTER, AlertBook
from sds.instance.alert_keys import WorkAlerts
from sds.instance.change_manager_check import credential_taken
from sds.instance.credential_lane import CredentialLane, CredentialReport
from sds.instance.credential_settings import (
    CREDENTIAL_CHECK_EVERY,
    CREDENTIAL_CHECK_TIME_LIMIT,
)
from sds.instance.heartbeat_settings import (
    ALERT_PATH_TIME_LIMIT,
    LANE_TIME_LIMIT,
    PASS_TIME_LIMIT,
)
from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER
from sds.instance.instance_secrets import client_of
from sds.instance.member_stations import EachMembersStation, ReadsRepositories
from sds.instance.off_the_loop import (
    RECORD_BACKUP,
    REPORTS,
    Background,
    Lane,
    ReporterOffTheLoop,
    Reports,
    SenderOffTheLoop,
    StationOffTheLoop,
)
from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER, CHANGE_MANAGER_HOST
from sds.instance.record_backup_lane import (
    TIME_LIMIT,
    RecordBackupLane,
    RecordBackupReport,
    record_resource,
)
from sds.instance.reporting import Looked, NamedLane, SaysWhereItLooked
from sds.instance.run_settings import (
    INSTANCE_NAME,
    MODEL_ATTEMPTS,
    MODEL_NAME,
    PASS_EVERY,
    READ_TIMEOUT,
    budget_cost,
)
from sds.instance.runner_alerts import path_check, raise_exposure
from sds.instance.runner_health import Limits, RunnerHealth
from sds.instance.settings import Settings
from sds.intake.backup_lane import BackupLane, BackupMissed, BackupReport
from sds.intake.backup_settings import BACKUP_AT, BACKUP_GRACE, HOUSE_RULE_5_OFF
from sds.intake.client_ages_lane import ClientAgeReport, ClientAgesLane
from sds.intake.exposed_rotations_lane import ExposedRotationReport, ExposedRotationsLane
from sds.intake.exposure_lane import ExposureLane, ExposureReport
from sds.intake.exposure_settings import (
    EXPOSURE_RAISED_AGAIN_EVERY,
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    EXPOSURE_TELLS_THE_WARDEN,
    EXPOSURE_WARDEN_NOT_TOLD_FOR,
)
from sds.intake.fact_texts import FACT_TEXTS
from sds.intake.kinds_of_fact import KINDS_OF_FACT
from sds.intake.npm_reports import KnownVulnerability, NpmReport
from sds.intake.npm_settings import NPM_READ_EVERY
from sds.intake.npm_updates import NpmDependencies, NpmReporter
from sds.intake.restart_lane import AppBack, AppDown, OnAgain, RestartLane, RestartReport
from sds.intake.restart_settings import (
    HOUSE_RULE_4_OFF,
    RESTART_ATTEMPTS,
    RESTART_LANE_EVERY,
    RESTART_WINDOW,
)
from sds.intake.rotation_lane import RotationLane, RotationReport
from sds.intake.rotation_settings import ROTATION_AGE, ROTATION_LANE_EVERY
from sds.intake.stage import IntakeStage
from sds.make.attempt import MODULE as MODEL_LOOP
from sds.make.attempt_read import AttemptReadStation
from sds.make.launch_settings import (
    INSTALL_TIME_LIMIT,
    LAUNCH_CPU,
    LAUNCH_MEMORY,
    LAUNCH_TIME_LIMIT,
)
from sds.make.model_loop import ModelLoop
from sds.make.stage import MakeStage
from sds.make.step_ask_pause import STEP_ASK_PAUSE, is_a_later_ask_of_a_step
from sds.members_and_directives.footprint import (
    ReadsDatabases,
    ReadsMakeParts,
    ReadsReleaseParts,
)
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.members_and_directives.version_limits import ReadsVersionLimits
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.repository_token import GitHubTokens, RepositoryToken
from sds.modules.github.station import GitHubStation
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.call import MODULE as HEALTH
from sds.modules.health.reader import HealthReader
from sds.modules.health.station import HealthStation
from sds.modules.model_station.contract import TalksToAModel
from sds.modules.npm_registry.reader import NpmRegistryReader
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.modules.running_commit.station import RunningCommitStation
from sds.modules.secret_store.station import (
    BacksUpDatabases,
    LandlordAsks,
    RestartsApps,
    RunsMigrations,
    SecretStoreStation,
)
from sds.modules.toolchain.spec_form_call import MODULE as TOOLCHAIN
from sds.modules.toolchain.station import ToolchainStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import Orchestrator
from sds.orchestrator.held_updates import HeldUpdatesOnTheRecord
from sds.orchestrator.limit_settings import DECIDE_REMINDER_AFTER, TIME_LIMIT_SETTING_OF
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.paused_reads import PausedReads
from sds.orchestrator.record import Record
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Station, Stations
from sds.orchestrator.stop import WardensStop
from sds.propose.draft_station import DraftStation
from sds.propose.draft_tries import DRAFT_TRIES
from sds.propose.size_limit import SIZE_LIMIT
from sds.propose.stage import ProposeStage
from sds.record.member_record import MemberRecord
from sds.record.onboardings import Onboardings
from sds.record.work_list import WorkList
from sds.record.work_pages import WorkPages
from sds.release.deploy_pause import DEPLOY_PAUSE, is_a_later_deploy_try
from sds.release.stage import ReleaseStage
from sds.release.switch_pause import is_a_later_switch_try, switch_pause
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.member_checks_pause import MEMBER_CHECKS_PAUSE, is_a_member_checks_read
from sds.verify.stage import VerifyStage
from sds.watch_and_report.read_pause import READ_PAUSE
from sds.watch_and_report.slower_reads import SLOWER_READ_EVERY, SlowerReads
from sds.watch_and_report.stage import WatchAndReportStage
from sds.watch_and_report.wait import WAIT


class RecordOfWork(Record, WorkList, Protocol):
    """The record of work, which the orchestrator adds to, and which lists every work it holds."""


class RecordAndPages(RecordOfWork, WorkPages, Protocol):
    """The record of work, which also gives its works by the page, for the web application."""


type Report = (
    NpmReport
    | KnownVulnerability
    | RestartReport
    | AppDown
    | AppBack
    | OnAgain
    | BackupReport
    | BackupMissed
    | RotationReport
    | ExposureReport
    | ExposedRotationReport
    | ClientAgeReport
    | CredentialReport
    | RecordBackupReport
    | Looked
)


class ChangesRolePasswords(Protocol):
    """What the record's password's rotation needs of the landlord's role password caller."""

    def change(self, resource: str, verifier: SecretValue) -> RolePasswordAnswer: ...


@dataclass(frozen=True, kw_only=True)
class Outside:
    """What the instance reaches outside itself. `engine` opens the record's database as the
    running part, which health reads. `members` gives the client's members, a `Portfolio` or
    `Unread`. `onboardings` is the client's member record, as the paths read and answer its
    onboardings. `person` is the station a person answers at, which stands in for a
    module that isn't joined. `launch_image` is the image Make's launches start from, pinned by its
    digest (rule 33). `landlord` is the landlord caller, which only the secret store station is
    handed; `repositories` gives each member's GitHub repository and the landlord's name for it;
    `model` is the model station's adapter the settings pick, which alone holds its credential.
    `restarts`, `backups`, and `migrations` are the landlord's restart, backup, and migrate
    callers, which only the secret store station is handed, but for `backups`, which the lane
    that has the record backed up asks too. `databases` gives each member's footprint's
    databases. `npm` builds the npm members' reader from where it asks for a GitHub token and the
    clock that token's expiry is checked against: `wire` gives it the secret store station, never
    the landlord caller. `ages` reads when each secret SDS rotates, or keeps for the Warden, last
    changed, for house rule 2's lane and the ages lane, and `client_ages` when each of the client's
    own secrets did, in the client's other project. `store`, `writer`, and `temporaries` read,
    write, and keep the temporaries of the secrets SDS rotates, in SDS's own project for the client,
    for house rule 2's rotation; only the secret store station is handed them, but for `store` and
    `temporaries`, which the lane that puts Change Manager's credential back reads that credential
    from. `role_passwords` asks the landlord to change the record's role's password, `signs_in` asks
    the record whether a value signs that role in, and `set_aside` gives what a rotation of it set
    aside, or None: each only for that rotation. `rotation_turn` is held while one of the instance's
    processes looks for a secret's open rotation and starts one."""

    record: RecordAndPages
    engine: Engine
    member_record: MemberRecord
    members: Callable[[], object]
    onboardings: Onboardings
    stop: WardensStop
    person: Station
    sender: SendsAlerts
    outbound: Outbound
    npm: Callable[[GitHubTokens, Callable[[], datetime]], NpmDependencies]
    whats_known: ReadsWhatsKnown
    version_limits: ReadsVersionLimits
    release_parts: ReadsReleaseParts
    make_parts: ReadsMakeParts
    databases: ReadsDatabases
    launch_image: str
    landlord: LandlordAsks
    restarts: RestartsApps
    backups: BacksUpDatabases
    migrations: RunsMigrations
    repositories: ReadsRepositories
    ages: ReadsAges
    client_ages: ReadsAges
    store: SecretStore
    writer: SecretWriter
    temporaries: TemporarySecrets
    role_passwords: ChangesRolePasswords
    signs_in: Callable[[SecretValue], Answer]
    set_aside: Callable[[], tuple[SecretValue, ...] | None]
    rotation_turn: Callable[[], AbstractContextManager[None]]
    model: TalksToAModel


@dataclass(frozen=True)
class Wired:
    """`every` is the seconds the runner waits between passes; `instance` is the instance's name;
    `sender` is the book of the runner's alerts, which the alarm sends through too;
    `background` runs the work off the loop, which a runner asked to end waits for;
    `credential` is Change Manager's, which the web application checks each call against;
    `health` is what the runner tells of itself, which the health answer and the heartbeat read."""

    orchestrator: Orchestrator
    alarm: Alarm
    reporters: tuple[NamedLane[Report], ...]
    works: WorkList
    stop: WardensStop
    sender: AlertBook
    instance: str
    every: int
    credential: ChangeManagerCredential
    background: Background
    health: RunnerHealth


def wire(
    settings: Settings,
    outside: Outside,
    *,
    clock: Callable[[], datetime],
    credential: ChangeManagerCredential,
) -> Wired:
    """The instance's parts. `clock` gives the time, with a zone, which a launch's start and a
    GitHub token's expiry are checked against; `credential` is Change Manager's, read at the start.
    A value a part refuses raises, naming it."""
    name = settings.value_of(INSTANCE_NAME)
    timeout = settings.value_of(READ_TIMEOUT)
    secret_store = SecretStoreStation(
        Actor(ActorKind.MODULE, SECRET_STORE),
        outside.landlord,
        clock=clock,
        rotation=rotations(settings, outside, credential, timeout),
        restarts=outside.restarts,
        backups=outside.backups,
        migrations=outside.migrations,
    )
    model = Actor(ActorKind.MODEL, settings.value_of(MODEL_NAME))
    background = Background()
    turn = PlacingTurn()
    limits = the_time_limits(settings)
    sender = AlertBook(
        SenderOffTheLoop(outside.sender, background),
        clock,
        timedelta(seconds=settings.value_of(ALERT_AGAIN_AFTER)),
        path_check(name),
        timedelta(seconds=settings.value_of(ALERT_PATH_TIME_LIMIT)),
    )
    orchestrator = Orchestrator(
        instance=Actor(ActorKind.INSTANCE, name),
        record=outside.record,
        stages=stages(settings, outside),
        stations=Stations(
            person=outside.person,
            model=StationOffTheLoop(
                DraftStation(
                    model,
                    outside.model,
                    outside.record,
                    size_limit=settings.value_of(SIZE_LIMIT),
                    tries=settings.value_of(DRAFT_TRIES),
                    clock=clock,
                    others=ModelLoop(
                        model,
                        outside.model,
                        secret_store,
                        outside.record,
                        stop=outside.stop,
                        clock=clock,
                        sleep=time.sleep,
                    ),
                ),
                background,
            ),
            modules=module_stations(
                outside,
                secret_store,
                background,
                clock=clock,
                timeout=timeout,
                read_pause=settings.value_of(READ_PAUSE),
                slower_reads=timedelta(seconds=settings.value_of(SLOWER_READ_EVERY)),
                limits=limits,
                member_checks_pause=settings.value_of(MEMBER_CHECKS_PAUSE),
                deploy_pause=settings.value_of(DEPLOY_PAUSE),
                step_ask_pause=settings.value_of(STEP_ASK_PAUSE),
                switch_pause=switch_pause(settings),
                turn=turn,
            ),
        ),
        stop=outside.stop,
        budget=the_budget(settings),
        limits=limits,
        size_limit=settings.value_of(SIZE_LIMIT),
        wait=settings.value_of(WAIT),
        decide_reminder_after=timedelta(seconds=settings.value_of(DECIDE_REMINDER_AFTER)),
        members=outside.member_record,
        facts=KINDS_OF_FACT,
        texts=FACT_TEXTS,
        version_limits=outside.version_limits,
        held_updates=HeldUpdatesOnTheRecord(outside.record),
        release_parts=outside.release_parts,
        make_parts=outside.make_parts,
        works=outside.record,
    )
    alarm = Alarm(
        orchestrator,
        sender,
        WorkAlerts(name),
        settings.value_of(RAISE_HELD_AGAIN_AFTER),
    )
    npm = NpmReporter(
        dependencies=outside.npm(secret_store, clock),
        registry=NpmRegistryReader(outside.outbound, timeout=timeout),
        record=outside.member_record,
        works=outside.record,
        members=outside.members,
        stop=outside.stop,
        every=timedelta(seconds=settings.value_of(NPM_READ_EVERY)),
    )
    health = RunnerHealth(
        Limits(
            a_pass=settings.value_of(PASS_EVERY) + settings.value_of(PASS_TIME_LIMIT),
            a_lane=settings.value_of(LANE_TIME_LIMIT),
            alerts=settings.value_of(ALERT_PATH_TIME_LIMIT),
        ),
        sender.path,
    )

    def on_the_loop[R](lane: str, reporter: Reports[R]) -> NamedLane[R]:
        return NamedLane(lane, health.timed(lane, reporter))

    def off_the_loop[R](
        lane: str,
        reporter: Reports[R],
        *,
        only_alerts: bool = False,
        runs_in: Lane = REPORTS,
        limit: float | None = None,
    ) -> NamedLane[R]:
        timed = health.timed(lane, reporter, limit)
        return NamedLane(lane, ReporterOffTheLoop(timed, background, runs_in), only_alerts)

    restarts = restart_lane(settings, outside, timeout)
    exposures = exposure_lane(settings, outside, name)
    return Wired(
        orchestrator=orchestrator,
        alarm=alarm,
        reporters=(
            off_the_loop("the npm lane", SaysWhereItLooked(npm)),
            # It asks the stop itself before each restart, and only alerts while it isn't clear.
            off_the_loop(
                "house rule 4's restart lane", SaysWhereItLooked(restarts), only_alerts=True
            ),
            on_the_loop(
                "house rule 5's backup lane", SaysWhereItLooked(backup_lane(settings, outside))
            ),
            # It asks the stop itself before it starts a rotation. A secret's age is raised, and an
            # exposure told, while it isn't clear: neither acts on anything.
            off_the_loop(
                "house rule 2's rotation lane", rotation_lane(settings, outside), only_alerts=True
            ),
            off_the_loop(
                "the exposed credentials' lane", SaysWhereItLooked(exposures), only_alerts=True
            ),
            off_the_loop(
                "the exposed secrets' rotations' lane",
                SaysWhereItLooked(ExposedRotationsLane(outside.record, outside.stop)),
                only_alerts=True,
            ),
            off_the_loop(
                "the ages lane of the secrets SDS doesn't rotate",
                client_ages_lane(settings, outside),
                only_alerts=True,
            ),
            off_the_loop(
                "Change Manager's credential's lane",
                credential_lane(settings, outside, name, timeout, turn, credential),
            ),
            off_the_loop(
                "the record's backup lane",
                record_backup_lane(settings, outside, name, clock),
                runs_in=RECORD_BACKUP,
                limit=TIME_LIMIT,
            ),
        ),
        works=outside.record,
        stop=outside.stop,
        sender=sender,
        instance=name,
        every=settings.value_of(PASS_EVERY),
        credential=credential,
        background=background,
        health=health,
    )


def the_time_limits(settings: Settings) -> TimeLimits:
    return TimeLimits(
        {
            stage: timedelta(seconds=settings.value_of(setting))
            for stage, setting in TIME_LIMIT_SETTING_OF.items()
        }
    )


def restart_lane(settings: Settings, outside: Outside, timeout: float) -> RestartLane:
    """House rule 4's lane, from its settings. Its reads of an app's health are the health
    module's, and an app that's couldn't check is raised past Intake's time limit."""
    limits = the_time_limits(settings)

    def health(host: str, path: str) -> HealthAnswer:
        return HealthReader(host, path, outside.outbound, timeout=timeout).read()

    return RestartLane(
        members=outside.members,
        parts=outside.release_parts,
        health=health,
        record=outside.member_record,
        works=outside.record,
        stop=outside.stop,
        off=settings.value_of(HOUSE_RULE_4_OFF),
        every=timedelta(seconds=settings.value_of(RESTART_LANE_EVERY)),
        attempts=settings.value_of(RESTART_ATTEMPTS),
        window=timedelta(seconds=settings.value_of(RESTART_WINDOW)),
        couldnt_check_after=limits.of(Stage.INTAKE),
        limits=limits,
    )


def backup_lane(settings: Settings, outside: Outside) -> BackupLane:
    """House rule 5's lane, from its settings."""
    return BackupLane(
        members=outside.members,
        databases=outside.databases,
        record=outside.member_record,
        works=outside.record,
        stop=outside.stop,
        off=settings.value_of(HOUSE_RULE_5_OFF),
        at=settings.value_of(BACKUP_AT),
        grace=timedelta(seconds=settings.value_of(BACKUP_GRACE)),
    )


def record_backup_lane(
    settings: Settings, outside: Outside, instance: str, clock: Callable[[], datetime]
) -> RecordBackupLane:
    """The lane that has the landlord back up the instance's own record, as the instance, at the
    members' backups' time and grace."""
    return RecordBackupLane(
        client=client_of(settings).name,
        by=Actor(ActorKind.INSTANCE, instance),
        record=outside.record,
        back_up=outside.backups.back_up,
        clock=clock,
        stop=outside.stop,
        at=settings.value_of(BACKUP_AT),
        grace=timedelta(seconds=settings.value_of(BACKUP_GRACE)),
    )


def rotation_lane(settings: Settings, outside: Outside) -> RotationLane:
    """House rule 2's lane, from its settings. It reports as the secret store module, for the client
    the ages are read for."""
    return RotationLane(
        client=outside.ages.client,
        works=outside.record,
        ages=outside.ages,
        stop=outside.stop,
        by=Actor(ActorKind.MODULE, SECRET_STORE),
        turn=outside.rotation_turn,
        rotation_age=timedelta(seconds=settings.value_of(ROTATION_AGE)),
        every=timedelta(seconds=settings.value_of(ROTATION_LANE_EVERY)),
    )


def exposure_lane(settings: Settings, outside: Outside, instance: str) -> ExposureLane:
    """The lane that raises each exposed credential SDS can't rotate, as the instance, from its
    settings."""
    every_for = settings.value_of(EXPOSURE_RAISED_AGAIN_EVERY_FOR)
    return ExposureLane(
        works=outside.record,
        by=Actor(ActorKind.INSTANCE, instance),
        raise_to_warden=partial(raise_exposure, outside.sender, instance),
        every=timedelta(seconds=settings.value_of(EXPOSURE_RAISED_AGAIN_EVERY)),
        every_for={member: timedelta(seconds=every) for member, every in every_for.items()},
        tells_the_warden=settings.value_of(EXPOSURE_TELLS_THE_WARDEN),
        warden_not_told_for=settings.value_of(EXPOSURE_WARDEN_NOT_TOLD_FOR),
    )


def client_ages_lane(settings: Settings, outside: Outside) -> ClientAgesLane:
    """The lane that tracks the age of the secrets SDS doesn't rotate, at house rule 2's rotation
    age, as often as house rule 2's lane runs."""
    return ClientAgesLane(
        client=outside.client_ages.client,
        ages=outside.client_ages,
        own=outside.ages,
        age=timedelta(seconds=settings.value_of(ROTATION_AGE)),
        every=timedelta(seconds=settings.value_of(ROTATION_LANE_EVERY)),
    )


def credential_lane(
    settings: Settings,
    outside: Outside,
    instance: str,
    timeout: float,
    turn: PlacingTurn,
    credential: ChangeManagerCredential,
) -> CredentialLane:
    """The lane that keeps `credential`'s listing to the record, and puts Change Manager's
    credential back when the instance refuses what it holds, as the instance, from its settings."""
    taken = credential_check(settings, outside, timeout)
    put_back = PutBack(
        by=Actor(ActorKind.INSTANCE, instance),
        store=outside.store,
        works=outside.record,
        place=outside.landlord.place_secret,
        container=settings.value_of(CHANGE_MANAGER_CONTAINER),
        taken=taken,
        stop=outside.stop,
        turn=turn,
    )
    listing = ListingInTurn(credential, outside.record, outside.store, outside.temporaries, turn)
    return CredentialLane(
        relist=listing.run,
        check=taken,
        put_back=put_back.run,
        every=timedelta(seconds=settings.value_of(CREDENTIAL_CHECK_EVERY)),
        time_limit=timedelta(seconds=settings.value_of(CREDENTIAL_CHECK_TIME_LIMIT)),
    )


def credential_check(settings: Settings, outside: Outside, timeout: float) -> Callable[[], Answer]:
    """Change Manager's own check, asked at its host, of whether the instance takes the credential
    it holds."""
    return partial(
        credential_taken,
        settings.value_of(CHANGE_MANAGER_HOST),
        outside.outbound,
        timeout=timeout,
    )


def rotation(
    settings: Settings, outside: Outside, credential: ChangeManagerCredential, timeout: float
) -> Rotation:
    """House rule 2's rotation of Change Manager's credential, for the client the settings name, as
    the store, the writer, and the temporaries serve it. It places the new value in the container
    the landlord names as its setting gives, and reads Change Manager's live health at its host.
    Whether the new value opens the instance's paths is Change Manager's own check, asked at its
    host, since only a call Change Manager makes proves it holds the value; whether a value opens
    them otherwise is asked of `credential`, the listing every one of the instance's paths
    checks."""
    host = settings.value_of(CHANGE_MANAGER_HOST)

    def health() -> HealthAnswer:
        return HealthReader(host, LIVE_PATH, outside.outbound, timeout=timeout).read()

    def opens(value: SecretValue) -> Answer:
        return Answer.PASSED if credential.opens(value) else Answer.FAILED

    return Rotation(
        client=client_of(settings),
        store=outside.store,
        writer=outside.writer,
        temporaries=outside.temporaries,
        place=outside.landlord.place_secret,
        container=settings.value_of(CHANGE_MANAGER_CONTAINER),
        accepted=credential,
        opens=opens,
        taken=credential_check(settings, outside, timeout),
        health=health,
    )


def record_rotation(settings: Settings, outside: Outside) -> RecordRotation:
    """House rule 2's rotation of the record's password, for the client the settings name: the
    landlord changes the role's password in the record it names for the client."""
    client = client_of(settings)
    return RecordRotation(
        client=client,
        store=outside.store,
        writer=outside.writer,
        temporaries=outside.temporaries,
        change=partial(outside.role_passwords.change, record_resource(client.name)),
        signs_in=outside.signs_in,
        set_aside=outside.set_aside,
    )


def rotations(
    settings: Settings, outside: Outside, credential: ChangeManagerCredential, timeout: float
) -> Rotations:
    """The rotation of each secret SDS rotates."""
    return Rotations(
        {
            CHANGE_MANAGER_CREDENTIAL: rotation(settings, outside, credential, timeout),
            RECORD_PASSWORD: record_rotation(settings, outside),
        }
    )


def the_budget(settings: Settings) -> Budget:
    """Rule 37's budget, from its settings: the conveyor's, which Make's stage holds too."""
    return Budget(attempts=settings.value_of(MODEL_ATTEMPTS), cost=budget_cost(settings))


def stages(settings: Settings, outside: Outside) -> dict[Stage, StageContract]:
    """Each of the seven stages, in order. Each stage declares `stage` as a class variable, which
    Pyright doesn't take as meeting the contract's `stage` attribute, so the map is cast."""
    return cast(
        dict[Stage, StageContract],
        {
            Stage.INTAKE: IntakeStage(),
            Stage.PROPOSE: ProposeStage(),
            Stage.DECIDE: DecideStage(kinds=frozenset(KINDS_OF_CHANGE), reads=outside.whats_known),
            Stage.MAKE: MakeStage(
                image=outside.launch_image,
                cpu_millicores=settings.value_of(LAUNCH_CPU),
                memory_mib=settings.value_of(LAUNCH_MEMORY),
                launch_time_limit_s=settings.value_of(LAUNCH_TIME_LIMIT),
                install_time_limit_s=settings.value_of(INSTALL_TIME_LIMIT),
                budget=the_budget(settings),
            ),
            Stage.VERIFY: VerifyStage(kind_checks=KIND_CHECKS),
            Stage.RELEASE: ReleaseStage(),
            Stage.WATCH_AND_REPORT: WatchAndReportStage(),
        },
    )


def module_stations(
    outside: Outside,
    secret_store: SecretStoreStation,
    background: Background,
    *,
    clock: Callable[[], datetime],
    timeout: float,
    read_pause: int,
    slower_reads: timedelta,
    limits: TimeLimits,
    member_checks_pause: int,
    deploy_pause: int,
    step_ask_pause: int,
    switch_pause: int,
    turn: PlacingTurn,
) -> Mapping[str, Station]:
    """The one place a module's station is registered, by its module's name. Each running-commit
    read waits `read_pause` seconds before it's read, and one that waits at Watch and report
    past its limit in `limits` is read once every `slower_reads` (`SlowerReads`); each try of
    Verify's member's checks read waits `member_checks_pause`, each try of Release's deploy ask
    after the first `deploy_pause`, and each ask after the first of a step still running at Make
    `step_ask_pause` (`PausedReads`). A rotation's switch waits its `turn` (`SwitchInTurn`), and
    each try of it after the first waits `switch_pause` too, once it has the turn. `background`
    runs each call that reaches outside the instance off the loop, its pause's look at the clock
    included, so a call that's under way never starts its pause again."""
    outbound = outside.outbound

    def github(token: RepositoryToken) -> Station:
        actor = Actor(ActorKind.MODULE, GITHUB)
        return GitHubStation(actor, outbound, token, secret_store.read_out, timeout=timeout)

    def toolchain(token: RepositoryToken) -> Station:
        return ToolchainStation(
            Actor(ActorKind.MODULE, TOOLCHAIN), outbound, token, timeout=timeout
        )

    def each_members(build: Callable[[RepositoryToken], Station]) -> Station:
        return EachMembersStation(build, outside.record, outside.repositories, secret_store, clock)

    def later_asks_paused(station: Station) -> Station:
        return PausedReads(
            station, pause=step_ask_pause, clock=clock, pausing=is_a_later_ask_of_a_step
        )

    running_commit = RunningCommitStation(
        Actor(ActorKind.MODULE, RUNNING_COMMIT), outbound, timeout=timeout
    )
    reaches_outside: dict[str, Station] = {
        HEALTH: HealthStation(Actor(ActorKind.MODULE, HEALTH), outbound, timeout=timeout),
        RUNNING_COMMIT: SlowerReads(
            running_commit,
            PausedReads(running_commit, pause=read_pause, clock=clock),
            every=slower_reads,
            limits=limits,
            record=outside.record,
            clock=clock,
        ),
        GITHUB: later_asks_paused(
            PausedReads(
                each_members(github),
                pause=member_checks_pause,
                clock=clock,
                pausing=is_a_member_checks_read,
            )
        ),
        TOOLCHAIN: each_members(toolchain),
        SECRET_STORE: later_asks_paused(
            PausedReads(
                SwitchInTurn(
                    PausedReads(
                        secret_store,
                        pause=switch_pause,
                        clock=clock,
                        pausing=is_a_later_switch_try,
                    ),
                    turn,
                ),
                pause=deploy_pause,
                clock=clock,
                pausing=is_a_later_deploy_try,
            )
        ),
    }
    return {
        **{
            module: StationOffTheLoop(station, background)
            for module, station in reaches_outside.items()
        },
        MODEL_LOOP: AttemptReadStation(Actor(ActorKind.MODULE, MODEL_LOOP)),
    }
