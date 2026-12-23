"""Health: live names the build, and again in the model's one field for the running commit; ready
gives one of three answers (build quality 2).

Ready's tests open the record's database as the running part, granted through
`let_read_and_add`, as an instance does.
"""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from sds.checks.result import Answer, Result
from sds.instance.build_commit import COMMIT_FIELD
from sds.instance.web.application import web_application
from sds.record.engine import open_engine

# Port 1 on this machine: nothing answers there. The password is made up.
UNREACHABLE = "postgresql://someone:made-up-password@127.0.0.1:1/sds_test_unreachable"
# What ready says of the made-up runner, `LOOK`, whatever its status.
ABOUT = {
    "runner": "its passes finish in time",
    "lanes": {},
    "stop": "clear",
    "alerts": "passed",
    "heartbeat": "set up",
}


def test_live_names_the_build_as_the_running_commit_too(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live", "build": "build-a1", COMMIT_FIELD: "build-a1"}


def test_live_says_none_when_the_build_is_unknown_and_never_opens_the_database(ready_client):
    # The engine's address answers nothing, so a live that opened it would fail.
    response = ready_client(open_engine(UNREACHABLE), build=None).get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live", "build": None, COMMIT_FIELD: None}


def test_ready_when_every_migration_is_applied(ready_client, database):
    response = ready_client(database.engine("running")).get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"} | ABOUT


def test_not_ready_when_no_migration_is_applied(ready_client, new_database):
    empty = new_database()
    response = ready_client(empty.engine("running")).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not ready"
    assert "migrations" in response.json()["reason"]


def test_ready_on_a_record_one_release_ahead(ready_client, new_database):
    """The way back: a release's record, and the last release's code."""
    ahead = new_database().in_service()
    with ahead.engine("owner").begin() as connection:
        connection.execute(text("UPDATE public.alembic_version SET version_num = '0003_next'"))
    response = ready_client(ahead.engine("running")).get("/health/ready")
    assert (response.status_code, response.json()["status"]) == (200, "ready")


def test_not_ready_when_a_migration_the_build_doesnt_hold_is_applied(ready_client, new_database):
    extra = new_database().in_service()
    with extra.engine("owner").begin() as connection:
        connection.execute(text("INSERT INTO public.alembic_version VALUES ('not_ours')"))
    response = ready_client(extra.engine("running")).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not ready"


def test_couldnt_check_when_the_database_doesnt_answer(ready_client, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    response = ready_client(open_engine(UNREACHABLE)).get("/health/ready")
    assert response.status_code == 503
    answer = response.json()
    assert answer["status"] == "couldn't check"
    assert answer["reason"].endswith(": OperationalError")
    written = response.text + capsys.readouterr().out + caplog.text
    assert "the instance isn't ready" in written
    assert "made-up-password" not in written
    assert "someone" not in written


def test_couldnt_check_when_the_running_part_cant_read_the_migrations(ready_client, new_database):
    ungranted = new_database().migrated()
    response = ready_client(ungranted.engine("running")).get("/health/ready")
    assert response.status_code == 503
    assert (
        response.json()
        == {
            "status": "couldn't check",
            "reason": "the record's database or its migrations couldn't be read: ProgrammingError",
        }
        | ABOUT
    )


def test_not_ready_and_couldnt_check_give_different_reasons(ready_client, new_database):
    not_ready = ready_client(new_database().engine("running")).get("/health/ready").json()
    unchecked = ready_client(open_engine(UNREACHABLE)).get("/health/ready").json()
    assert not_ready["status"] != unchecked["status"]
    assert not_ready["reason"] != unchecked["reason"]


@pytest.mark.parametrize(
    ("result", "status", "said"),
    [
        (Result("alerts", Answer.PASSED), 200, {"status": "working"}),
        (Result("alerts", Answer.FAILED, "why"), 503, {"status": "failing", "reason": "why"}),
        (
            Result("alerts", Answer.COULDNT_CHECK, "why"),
            503,
            {"status": "couldn't check", "reason": "why"},
        ),
    ],
)
def test_health_shows_whether_alerts_arrive_and_the_rest_still_answers(
    path_inputs, sender, error_setup, database, result, status, said
):
    inputs = path_inputs | {"alerts": lambda: result}
    engine = database.in_service().engine("running")
    client = TestClient(web_application(None, engine, sender, error_setup, **inputs))
    response = client.get("/health/alerts")
    assert (response.status_code, response.json()) == (status, said)
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
