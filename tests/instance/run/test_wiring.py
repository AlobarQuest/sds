"""The wiring: an instance built from its checked settings and its outside parts."""

import functools
import inspect
import types
from collections import Counter
from dataclasses import replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets import deploy_call, launch_run_call
from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH, LandlordCaller
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch_read import READ_PATH
from sds.identity_and_secrets.landlord_launch_run import RUN_PATH, RunAsk
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.placing_turn import SwitchInTurn
from sds.instance.alert_book import AlertBook
from sds.instance.credential_lane import CredentialLane
from sds.instance.off_the_loop import (
    RECORD_BACKUP,
    REPORTS,
    ReporterOffTheLoop,
    SenderOffTheLoop,
    StationOffTheLoop,
)
from sds.instance.record_backup_lane import RecordBackupLane
from sds.instance.run_settings import (
    MODEL_ATTEMPTS,
    MODEL_COST,
    MODEL_NAME,
    MODEL_TOKEN_LIMIT,
    MODEL_WAY,
    PASS_EVERY,
)
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import wire
from sds.intake.backup_lane import BackupLane
from sds.intake.change_requests import ChangeRequests
from sds.intake.client_ages_lane import ClientAgesLane
from sds.intake.exposed_rotations_lane import ExposedRotationsLane
from sds.intake.exposure_lane import ExposureLane
from sds.intake.npm_updates import NpmReporter
from sds.intake.restart_lane import RestartLane
from sds.intake.rotation_lane import RotationLane
from sds.make.attempt import MODULE as MODEL_LOOP
from sds.make.model_loop import ModelLoop
from sds.make.names import INSTALL, WRITE
from sds.make.step_ask_pause import STEP_ASK_PAUSE
from sds.make.still_running import ask_names
from sds.modules.github import head_call, member_checks_call, round_write_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import RoundAsk
from sds.modules.health.call import MODULE as HEALTH
from sds.modules.model_station.contract import ModelAnswer, Said
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.modules.secret_store.station import SecretStoreStation
from sds.modules.toolchain import spec_form_call
from sds.modules.toolchain.spec_form_call import MODULE as TOOLCHAIN
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall
from sds.orchestrator.entries import BrokenDown, Called, Moved, Proposed, Replied, Requested
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.paused_reads import PausedReads
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import numbered, try_name
from sds.orchestrator.work_name import work_name
from sds.propose.draft_station import DraftStation
from sds.release.deploy import DEPLOY
from sds.release.deploy_pause import DEPLOY_PAUSE
from sds.verify.member_checks_pause import MEMBER_CHECKS_PAUSE
from sds.verify.stage import MEMBER_CHECKS
from sds.watch_and_report.read_again import READ
from sds.watch_and_report.read_pause import READ_PAUSE
from sds.watch_and_report.slower_reads import SLOWER_READ_EVERY
from tests.identity_and_secrets.landlord.conftest import MERGED, NOW, RESOURCE_NAME
from tests.instance.run.conftest import (
    CREDENTIAL,
    START,
    changed,
    let_the_work_off_the_loop_finish,
    unwrapped,
)
from tests.intake.npm.conftest import CLIENT, MEMBER
from tests.propose.draft.conftest import reply

WORK = "work-a"
GITHUB_HOST = "api.github.com"
RUN = RunAsk(launch="launch-1", step=1, command=("npm", "ci"), time_limit_s=600)
ROUND = RoundAsk(
    work=work_name(WORK, START),
    round=1,
    launch="launch-1",
    base=MERGED,
    message="A made-up message",
)
TASKS = ("Add the page.", "Link it from the menu.")


def test_it_joins_a_stage_for_each_of_the_seven(wired):
    stages = wired.orchestrator.stages
    assert list(stages) == list(Stage)
    assert all(stage.stage is name for name, stage in stages.items())


def test_it_registers_the_station_of_each_module_that_exists(wired):
    assert set(wired.orchestrator.stations.modules) == {
        HEALTH,
        RUNNING_COMMIT,
        GITHUB,
        TOOLCHAIN,
        SECRET_STORE,
        MODEL_LOOP,
    }


def test_the_budget_limits_and_schedule_come_from_the_settings(wired, settings):
    orchestrator = wired.orchestrator
    assert orchestrator.budget.attempts == settings.value_of(MODEL_ATTEMPTS)
    assert orchestrator.budget.cost == settings.value_of(MODEL_COST)
    for stage, setting in TIME_LIMIT_SETTING_OF.items():
        assert orchestrator.limits.of(stage) == timedelta(seconds=settings.value_of(setting))
    assert wired.every == settings.value_of(PASS_EVERY)
    assert orchestrator.instance.kind is ActorKind.INSTANCE


def test_all_that_reaches_outside_the_instance_runs_off_the_loop(wired):
    modules = wired.orchestrator.stations.modules
    on_the_loop = {
        module for module, held in modules.items() if not isinstance(held, StationOffTheLoop)
    }
    assert on_the_loop == {MODEL_LOOP}
    on_it = [each for each in wired.reporters if not isinstance(each.reporter, ReporterOffTheLoop)]
    assert [type(unwrapped(each)) for each in on_it] == [BackupLane]
    assert isinstance(wired.sender, AlertBook)
    assert any(isinstance(held, SenderOffTheLoop) for held in vars(wired.sender).values())


def test_the_model_station_is_proposes_draft_station_then_makes_model_loop(wired, outside):
    model = wired.orchestrator.stations.model
    assert isinstance(model, StationOffTheLoop)
    assert any(isinstance(held, DraftStation) for held in vars(model).values())
    assert _reaches(model, type(outside.model))
    assert _reaches(model, ModelLoop)


class Drafts:
    """A made-up model adapter that drafts every request the same way, and counts its sends."""

    def __init__(self):
        self.sends = 0

    def send(self, conversation, /, *, most_cost=None):
        self.sends += 1
        return ModelAnswer(Said.REPLIED, 4, text=reply(tasks=list(TASKS)))


def test_a_request_reaches_a_stored_proposal_version_and_its_tasks(settings, outside, clock):
    model = Drafts()
    wired = wire(settings, changed(outside, model=model), clock=clock, credential=CREDENTIAL)
    _requested(outside.record)
    orchestrator = replace(wired.orchestrator, change_requests=ChangeRequests.TAKEN)
    for _ in range(7):
        orchestrator.step(WORK, clock())
        let_the_work_off_the_loop_finish()
    entries = outside.record.entries(WORK)
    [proposed] = [entry for entry in entries if type(entry) is Proposed]
    [broken_down] = [entry for entry in entries if type(entry) is BrokenDown]
    assert proposed.by == Actor(ActorKind.MODEL, settings.value_of(MODEL_NAME))
    assert (proposed.version.client, proposed.version.member) == (CLIENT.name, MEMBER.name)
    assert (broken_down.number, broken_down.tasks) == (proposed.number, TASKS)
    assert model.sends == 1


def test_on_the_wardens_subscription_the_budgets_cost_is_the_token_limit(
    tmp_path, values, outside, clock
):
    path = tmp_path / "subscription.toml"
    changed = values | {MODEL_WAY.name: '["wardens_subscription"]'}
    path.write_text("".join(f"{name} = {value}\n" for name, value in changed.items()))
    settings = read_the_instances_settings(path)
    wired = wire(settings, outside, clock=clock, credential=CREDENTIAL)
    assert wired.orchestrator.budget.cost == settings.value_of(MODEL_TOKEN_LIMIT)


def test_the_npm_reporter_and_house_rules_4_5_and_2s_lanes_are_joined(wired):
    lanes = map(unwrapped, wired.reporters)
    npm, restarts, backups, rotations, exposures, exposed, *others = lanes
    client_ages, credentials, own_backup = others
    assert type(npm) is NpmReporter
    assert npm.every == timedelta(hours=6)
    assert type(restarts) is RestartLane
    assert (restarts.off, restarts.every, restarts.attempts) == (
        frozenset(),
        timedelta(seconds=300),
        3,
    )
    assert type(backups) is BackupLane
    assert (backups.off, backups.at, backups.grace) == (frozenset(), 120, timedelta(hours=2))
    assert type(rotations) is RotationLane
    assert (rotations.rotation_age, rotations.every) == (timedelta(days=90), timedelta(hours=1))
    assert type(exposures) is ExposureLane
    assert (exposures.every, exposures.every_for) == (timedelta(days=1), {})
    assert (exposures.tells_the_warden, exposures.warden_not_told_for) == (True, frozenset())
    assert type(exposed) is ExposedRotationsLane
    assert type(client_ages) is ClientAgesLane
    assert (client_ages.age, client_ages.every) == (timedelta(days=90), timedelta(hours=1))
    assert type(credentials) is CredentialLane
    limits = (credentials.every, credentials.time_limit)
    assert limits == (timedelta(minutes=5), timedelta(minutes=15))
    assert type(own_backup) is RecordBackupLane
    assert (own_backup.at, own_backup.grace) == (backups.at, backups.grace)


def test_each_reporter_off_the_loop_has_a_slot_of_its_own(wired):
    off = [each for each in wired.reporters if isinstance(each.reporter, ReporterOffTheLoop)]
    lanes = Counter(each.reporter.lane for each in off)
    assert lanes == {REPORTS: REPORTS.most, RECORD_BACKUP: RECORD_BACKUP.most}


def _requested(record):
    record.add(
        Requested(
            work=WORK,
            stage=Stage.INTAKE,
            round=1,
            by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "person-a"),
            at=START,
            text="Update left-pad.",
            client=CLIENT.name,
            member=MEMBER.name,
        )
    )


def _reach(wired, stage, module, ask, may_act_on=()):
    call = ModuleCall(name="call-1", ask=ask, module=module, may_act_on=may_act_on)
    station = wired.orchestrator.stations.taking(call, None)
    return station.call(Asked(work=WORK, stage=stage, round=1, call=call))


@pytest.mark.parametrize(
    ("stage", "module", "ask"),
    [
        (Stage.MAKE, GITHUB, head_call.ask_no_commit()),
        (Stage.RELEASE, GITHUB, head_call.ask(MERGED)),
        (Stage.MAKE, TOOLCHAIN, spec_form_call.ask("left-pad", MERGED)),
    ],
)
def test_make_and_release_reach_the_github_and_toolchain_stations_with_the_landlords_token(
    wired, record, registry, landlord, clock, stage, module, ask
):
    _requested(record)
    # The stand-in landlord's tokens expire an hour after its own time.
    clock.now = NOW
    reply = _reach(wired, stage, module, ask)
    assert reply.by == Actor(ActorKind.MODULE, module)
    assert [sent.path for sent in landlord.sent] == [GITHUB_TOKEN_PATH]
    [to_github] = [sent for sent in registry.sent if GITHUB_HOST in sent.url]
    assert to_github.headers["Authorization"].startswith("Bearer made-up-github-token")


def test_release_reaches_the_secret_store_station_and_the_landlord(wired, record, landlord):
    _requested(record)
    reply = _reach(
        wired,
        Stage.RELEASE,
        SECRET_STORE,
        deploy_call.ask(RESOURCE_NAME, MERGED),
        may_act_on=(MEMBER.name,),
    )
    assert reply.acted_on == (MEMBER.name,)
    assert [sent.path for sent in landlord.sent] == [DEPLOY_PATH]


def test_a_later_try_of_releases_deploy_waits_the_pause_its_setting_gives(
    tmp_path, values, outside, record, landlord, clock
):
    _requested(record)
    path = tmp_path / "paused.toml"
    paused = values | {DEPLOY_PAUSE.name: "30"}
    path.write_text("".join(f"{name} = {value}\n" for name, value in paused.items()))
    wired = wire(read_the_instances_settings(path), outside, clock=clock, credential=CREDENTIAL)
    ask = deploy_call.ask(RESOURCE_NAME, MERGED)
    call = ModuleCall(
        name=try_name(DEPLOY, 2), ask=ask, module=SECRET_STORE, may_act_on=(MEMBER.name,)
    )
    asked = Asked(work=WORK, stage=Stage.RELEASE, round=1, call=call)
    station = wired.orchestrator.stations.taking(call, None)
    assert station is not None
    assert station.call(asked) is None
    clock.later(29)
    assert station.call(asked) is None
    assert landlord.sent == []
    clock.later(1)
    reply = station.call(asked)
    assert reply is not None
    assert reply.acted_on == (MEMBER.name,)
    assert [sent.path for sent in landlord.sent] == [DEPLOY_PATH]


@pytest.mark.parametrize(
    ("name", "module", "path", "ask"),
    [
        (INSTALL, SECRET_STORE, RUN_PATH, launch_run_call.run_ask(RUN)),
        (WRITE, GITHUB, READ_PATH, round_write_call.ask(ROUND)),
    ],
)
def test_a_later_ask_of_a_step_still_running_waits_the_pause_its_setting_gives(
    tmp_path, values, outside, record, landlord, clock, name, module, path, ask
):
    _requested(record)
    # The stand-in landlord's tokens expire an hour after its own time.
    clock.now = NOW
    file = tmp_path / "paused.toml"
    paused = values | {STEP_ASK_PAUSE.name: "30"}
    file.write_text("".join(f"{name} = {value}\n" for name, value in paused.items()))
    wired = wire(read_the_instances_settings(file), outside, clock=clock, credential=CREDENTIAL)

    def asked(number):
        named = ask_names(name, number)[-1]
        call = ModuleCall(name=named, ask=ask, module=module, may_act_on=(MEMBER.name,))
        station = wired.orchestrator.stations.taking(call, None)
        assert station is not None
        return station.call(Asked(work=WORK, stage=Stage.MAKE, round=1, call=call))

    def reached():
        return [sent.path for sent in landlord.sent].count(path)

    assert asked(1) is not None
    assert reached() == 1
    assert asked(2) is None
    clock.later(29)
    assert asked(2) is None
    assert reached() == 1
    clock.later(1)
    assert asked(2) is not None
    assert reached() == 2


def test_a_running_commit_read_waits_the_pause_its_setting_gives(
    tmp_path, values, outside, registry, clock
):
    path = tmp_path / "paused.toml"
    paused = values | {READ_PAUSE.name: "30"}
    path.write_text("".join(f"{name} = {value}\n" for name, value in paused.items()))
    wired = wire(read_the_instances_settings(path), outside, clock=clock, credential=CREDENTIAL)
    ask = running_commit.ask("app.example.test", "/commit")
    assert _reach(wired, Stage.RELEASE, RUNNING_COMMIT, ask) is None
    clock.later(29)
    assert _reach(wired, Stage.RELEASE, RUNNING_COMMIT, ask) is None
    assert registry.sent == []
    clock.later(1)
    reply = _reach(wired, Stage.RELEASE, RUNNING_COMMIT, ask)
    assert reply is not None
    assert reply.by == Actor(ActorKind.MODULE, RUNNING_COMMIT)
    assert [sent.url for sent in registry.sent] == ["https://app.example.test/commit"]


def test_a_read_waiting_past_the_time_limit_is_made_as_often_as_its_setting_says(
    tmp_path, values, outside, record, registry, clock
):
    path = tmp_path / "slower.toml"
    slower = values | {SLOWER_READ_EVERY.name: "120"}
    path.write_text("".join(f"{name} = {value}\n" for name, value in slower.items()))
    settings = read_the_instances_settings(path)
    wired = wire(settings, outside, clock=clock, credential=CREDENTIAL)
    stage = Stage.WATCH_AND_REPORT
    by = Actor(ActorKind.MODULE, RUNNING_COMMIT)
    instance = wired.orchestrator.instance
    at = {"work": WORK, "stage": stage, "round": 1}
    record.add(Moved(**at, by=instance, at=clock()))
    ask = running_commit.ask("app.example.test", "/commit")
    call = ModuleCall(name=READ, ask=ask, module=RUNNING_COMMIT)
    station = wired.orchestrator.stations.taking(call, None)
    assert station is not None
    clock.later(settings.value_of(TIME_LIMIT_SETTING_OF[stage]) + 1)
    reply = station.call(Asked(work=WORK, stage=stage, round=1, call=call))
    assert reply is not None
    record.add(Called(**at, by=instance, at=clock(), call=call))
    record.add(Replied(**at, by=by, at=clock(), call_name=READ, reply=reply))
    again = Asked(work=WORK, stage=stage, round=1, call=replace(call, name=numbered(READ, 2)))
    sent = []
    for _ in range(9):
        assert station.call(again) is None
        sent.append(len(registry.sent))
        clock.later(30)
    assert sent == [1, 1, 1, 1, 2, 2, 2, 2, 3]


def test_a_member_checks_read_at_verify_waits_the_pause_its_setting_gives(
    tmp_path, values, outside, record, landlord, clock
):
    _requested(record)
    # The stand-in landlord's tokens expire an hour after its own time.
    clock.now = NOW
    path = tmp_path / "paused.toml"
    paused = values | {MEMBER_CHECKS_PAUSE.name: "30"}
    path.write_text("".join(f"{name} = {value}\n" for name, value in paused.items()))
    wired = wire(read_the_instances_settings(path), outside, clock=clock, credential=CREDENTIAL)
    call = ModuleCall(name=MEMBER_CHECKS, ask=member_checks_call.ask(MERGED), module=GITHUB)
    asked = Asked(work=WORK, stage=Stage.VERIFY, round=1, call=call)
    station = wired.orchestrator.stations.taking(call, None)
    assert station is not None
    assert station.call(asked) is None
    clock.later(29)
    assert station.call(asked) is None
    assert landlord.sent == []
    clock.later(1)
    reply = station.call(asked)
    assert reply is not None
    assert reply.by == Actor(ActorKind.MODULE, GITHUB)


def test_another_github_call_isnt_held_by_the_member_checks_pause(
    tmp_path, values, outside, record, clock
):
    _requested(record)
    clock.now = NOW
    path = tmp_path / "paused.toml"
    paused = values | {MEMBER_CHECKS_PAUSE.name: "30"}
    path.write_text("".join(f"{name} = {value}\n" for name, value in paused.items()))
    wired = wire(read_the_instances_settings(path), outside, clock=clock, credential=CREDENTIAL)
    assert _reach(wired, Stage.MAKE, GITHUB, head_call.ask_no_commit()) is not None


def test_a_work_whose_members_repository_cant_be_read_raises_and_sends_nothing(
    wired, record, registry, landlord
):
    record.add(
        Requested(
            work=WORK,
            stage=Stage.INTAKE,
            round=1,
            by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "person-a"),
            at=START,
            text="Update left-pad.",
            client=CLIENT.name,
            member="another-member",
        )
    )
    with pytest.raises(LookupError):
        _reach(wired, Stage.MAKE, GITHUB, head_call.ask_no_commit())
    assert landlord.sent == []
    assert registry.sent == []


def _reaches(start, kind):
    """Whether `kind` can be reached from `start` through attributes, containers, bound methods,
    partials, and closures, without passing through the secret store station."""
    seen, waiting = set(), [start]
    while waiting:
        held = waiting.pop()
        if id(held) in seen or isinstance(held, (str, bytes, int, float, type(None))):
            continue
        seen.add(id(held))
        if isinstance(held, kind):
            return True
        if isinstance(held, SecretStoreStation) or isinstance(held, type):
            continue
        if isinstance(held, types.MethodType):
            waiting.append(held.__self__)
        elif isinstance(held, types.FunctionType):
            waiting.extend(inspect.getclosurevars(held).nonlocals.values())
        elif isinstance(held, functools.partial):
            waiting.extend([held.func, *held.args, *held.keywords.values()])
        elif isinstance(held, dict):
            waiting.extend([*held.keys(), *held.values()])
        elif isinstance(held, (list, tuple, set, frozenset)):
            waiting.extend(held)
        elif hasattr(held, "__dict__"):
            waiting.extend(vars(held).values())
    return False


def test_no_station_but_the_secret_stores_is_handed_the_landlord_caller(wired, record, landlord):
    modules = wired.orchestrator.stations.modules
    off = modules[SECRET_STORE]
    assert isinstance(off, StationOffTheLoop)
    [asks] = [held for held in vars(off).values() if isinstance(held, PausedReads)]
    [paused] = [held for held in vars(asks).values() if isinstance(held, PausedReads)]
    [in_turn] = [held for held in vars(paused).values() if isinstance(held, SwitchInTurn)]
    [tries] = [held for held in vars(in_turn).values() if isinstance(held, PausedReads)]
    [secret_store] = [held for held in vars(tries).values() if isinstance(held, SecretStoreStation)]
    assert _reaches(vars(secret_store), LandlordCaller)
    for module, station in modules.items():
        if module != SECRET_STORE:
            assert not _reaches(station, LandlordCaller), module
