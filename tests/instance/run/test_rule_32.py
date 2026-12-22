"""Rule 32 for the refusal of change requests: only a release of SDS lifts it. No setting, and no
environment variable, changes what the wired instance does with a client's request."""

import pytest

from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS, read_the_instances_settings
from sds.instance.wiring import wire
from sds.intake.change_requests import CHANGE_REQUESTS, ChangeRequests
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Requested, StageLine
from sds.orchestrator.stages import ORDER, Stage
from tests.instance.run.conftest import CREDENTIAL, START
from tests.intake.npm.conftest import CLIENT, MEMBER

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
