"""Rule 32 in the wired instance. For the refusal of change requests: only a release of SDS lifts
it. No setting, and no environment variable, changes what the instance does with a client's request.
For house rules 4 and 5: the setting that turns one off for a member holds in the lane that acts
under it."""

import pytest

from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS, read_the_instances_settings
from sds.instance.wiring import wire
from sds.intake.backup_lane import BackupLane
from sds.intake.backup_settings import HOUSE_RULE_5_OFF
from sds.intake.change_requests import CHANGE_REQUESTS, ChangeRequests
from sds.intake.restart_lane import RestartLane, Then
from sds.intake.restart_settings import HOUSE_RULE_4_OFF
from sds.members_and_directives.footprint import Databases, Deploys
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Requested, StageLine
from sds.orchestrator.stages import ORDER, Stage
from tests.instance.run.conftest import CREDENTIAL, START, changed, unwrapped
from tests.intake.npm.conftest import CLIENT, MEMBER
from tests.modules.running_commit.conftest import reply_with

WORK = "work-a"


def test_rule_32_this_release_refuses_change_requests():
    assert CHANGE_REQUESTS is ChangeRequests.REFUSED


def test_rule_32_the_wired_instance_refuses_a_request_and_calls_no_station(
    settings_file, outside, record, clock, monkeypatch
):
    """The outside's model adapter fails the test if it's sent anything."""
    for name in ("CHANGE_REQUESTS", "SDS_CHANGE_REQUESTS"):
        monkeypatch.setenv(name, ChangeRequests.TAKEN.value)
    settings = read_the_instances_settings(settings_file)
    wired = wire(settings, outside, clock=clock, credential=CREDENTIAL)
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
    steps = [wired.orchestrator.step(WORK, clock()) for _ in range(5)]
    assert steps[-1].kind is StepKind.FINISHED
    entries = record.entries(WORK)
    lines = [entry for entry in entries if isinstance(entry, StageLine)]
    assert [(line.stage, line.outcome) for line in lines] == [
        (stage, Outcome.NOTHING_NEEDED) for stage in ORDER
    ]
    assert not any(isinstance(entry, Called) for entry in entries)


@pytest.mark.parametrize("name", ["change_requests", "take_change_requests"])
def test_rule_32_a_setting_that_would_lift_it_refuses_the_start(settings_file, name):
    settings_file.write_text(f'{settings_file.read_text()}{name} = "taken"\n')
    with pytest.raises(SettingsRefusedError) as refused:
        read_the_instances_settings(settings_file)
    assert any(name in problem for problem in refused.value.problems)


def test_rule_32_no_declared_setting_is_about_change_requests():
    assert not [each.name for each in THE_INSTANCES_SETTINGS if "request" in each.name]


class AppAndDatabase:
    """The member's footprint: one app that deploys, and one database that's ready."""

    def release_part(self, member):
        host = "member-a.example.test"
        return MEMBER, Deploys(
            member=MEMBER,
            app="member-a-app",
            running_commit_host=host,
            running_commit_path="/version",
            health_host=host,
            health_path="/health",
        )

    def databases(self, member):
        return MEMBER, Databases(MEMBER, ("member-a-db",))


@pytest.fixture
def lane(settings_file, outside, registry, clock):
    """The wired instance's lane of a kind, with one setting changed in its file, over a member
    whose app answers every health check with a 503."""
    registry.answer(reply_with({}, status=503))

    def wired_lane(kind, setting, value):
        text = settings_file.read_text()
        assert f"{setting.name} = []\n" in text
        settings_file.write_text(text.replace(f"{setting.name} = []", f"{setting.name} = {value}"))
        parts = AppAndDatabase()
        wired = wire(
            read_the_instances_settings(settings_file),
            changed(outside, release_parts=parts, databases=parts),
            clock=clock,
            credential=CREDENTIAL,
        )
        [found] = [held for held in map(unwrapped, wired.reporters) if isinstance(held, kind)]
        return found

    return wired_lane


@pytest.mark.parametrize("off", [False, True])
def test_rule_32_house_rule_4_turned_off_in_the_settings_starts_no_restart(
    lane, record, clock, off
):
    restarts = lane(RestartLane, HOUSE_RULE_4_OFF, f'["{MEMBER.name}"]' if off else "[]")
    down = restarts.report(clock())[0]
    assert down.then is (Then.TURNED_OFF if off else Then.RESTARTED)
    assert len(record.works()) == (0 if off else 1)


@pytest.mark.parametrize("off", [False, True])
def test_rule_32_house_rule_5_turned_off_in_the_settings_starts_no_backup(lane, record, clock, off):
    backups = lane(BackupLane, HOUSE_RULE_5_OFF, f'["{MEMBER.name}"]' if off else "[]")
    assert len(backups.report(clock())) == (0 if off else 1)
    assert len(record.works()) == (0 if off else 1)
