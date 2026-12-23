"""The instance's application on the real wiring: `/health/ready` gives what the runner last told of
itself without waiting for it, and `/health/alerts` what the real alert book holds."""

import threading
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from sds.instance.runner import Runner
from sds.instance.runner_health import LaneState, RunnerState
from sds.instance.serving import instance_application
from sds.instance.wiring import wire
from tests.instance.run.conftest import CREDENTIAL, let_the_work_off_the_loop_finish
from tests.instance.run.heartbeat.conftest import LIMITS
from tests.record.conftest import database, server

__all__ = ["database", "server"]


@pytest.fixture
def client_of(settings, outside, heartbeat, clock):
    def build(wired, **parts):
        given = {"outside": outside, "heartbeat": heartbeat} | parts
        application = instance_application(
            settings, wired, given["outside"], given["heartbeat"], "1" * 40, clock=clock
        )
        return TestClient(application)

    return build


def a_pass(wired, clock):
    Runner(wired, clock, wait=lambda seconds: True).run(threading.Event())


def test_the_alerts_answer_is_the_real_alert_books(wired, clock, hub, client_of):
    client = client_of(wired)

    def alerts():
        response = client.get("/health/alerts")
        return response.status_code, response.json()["status"]

    assert alerts() == (503, "couldn't check")
    hub.raises = OSError("made-up")
    a_pass(wired, clock)
    assert alerts() == (503, "failing")
    hub.raises = None
    a_pass(wired, clock)
    assert alerts() == (200, "working")


def test_a_late_runner_is_not_ready_with_no_database_asked(on_ticks, ticks, client_of):
    """The engine's address answers nothing, so asking it would be couldn't check."""
    wired = on_ticks()
    ticks.later(LIMITS.a_pass + 1)
    response = client_of(wired).get("/health/ready")
    assert response.status_code == 503
    answer = response.json()
    assert (answer["status"], answer["reason"]) == ("not ready", RunnerState.LATE.value)


def test_ready_gives_each_lane_the_stop_the_alerts_and_the_heartbeat(
    settings, outside, clock, database, client_of
):
    parts = replace(outside, engine=database.in_service().engine("running"))
    wired = wire(settings, parts, clock=clock, credential=CREDENTIAL)
    client = client_of(wired, outside=parts)
    before = client.get("/health/ready")
    assert (before.status_code, before.json()["status"]) == (503, "couldn't check")
    assert before.json()["stop"] == "not read yet"

    a_pass(wired, clock)
    let_the_work_off_the_loop_finish()
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "runner": RunnerState.IN_TIME.value,
        "lanes": {lane.name: LaneState.IN_TIME.value for lane in wired.reporters},
        "stop": "clear",
        "alerts": "passed",
        "heartbeat": "set up",
    }
    assert len(wired.reporters) == 8
