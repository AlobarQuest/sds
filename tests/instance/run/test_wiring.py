"""The wiring: an instance built from its checked settings and its outside parts."""

from datetime import timedelta

from sds.instance.run_settings import MODEL_ATTEMPTS, MODEL_COST, PASS_EVERY
from sds.instance.wiring import module_stations
from sds.modules.health.call import MODULE as HEALTH
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage


def test_it_joins_a_stage_for_each_of_the_seven(wired):
    stages = wired.orchestrator.stages
    assert list(stages) == list(Stage)
    assert all(stage.stage is name for name, stage in stages.items())


def test_it_registers_the_stations_that_exist_as_modules(wired):
    assert set(wired.orchestrator.stations.modules) == {HEALTH, RUNNING_COMMIT}


def test_each_module_station_replies_as_its_module(outside):
    stations = module_stations(outside.outbound, timeout=5)
    assert all(station._actor.kind is ActorKind.MODULE for station in stations.values())


def test_the_budget_limits_and_schedule_come_from_the_settings(wired, settings):
    orchestrator = wired.orchestrator
    assert orchestrator.budget.attempts == settings.value_of(MODEL_ATTEMPTS)
    assert orchestrator.budget.cost == settings.value_of(MODEL_COST)
    for stage, setting in TIME_LIMIT_SETTING_OF.items():
        assert orchestrator.limits.of(stage) == timedelta(seconds=settings.value_of(setting))
    assert wired.every == settings.value_of(PASS_EVERY)
    assert orchestrator.instance.kind is ActorKind.INSTANCE


def test_the_npm_reporter_is_joined(wired):
    assert len(wired.reporters) == 1
