"""The app's own asks while its move to the landlord's build is half done, and after it."""

import json
import threading

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.identity_and_secrets.landlord_logs import LINES_KEY, LOGS_PATH
from sds.identity_and_secrets.landlord_migrate import MIGRATE_PATH
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.landlord.build_moves import UNDER_WAY, at_rest
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, log_lines, start_body, until_done
from tests.landlord.creates.conftest import app_body
from tests.landlord.migrate.conftest import migrate_body
from tests.landlord.move_build.conftest import (
    DATABASES_NAME,
    NAME,
    OLD,
    OTHERS,
    OTHERS_NAME,
    SITES,
)

MIGRATION = migrate_body(app=NAME, resource=DATABASES_NAME)
ASKS = {
    DEPLOY_PATH: {"resource": NAME, "commit": OTHER_COMMIT},
    SET_PATH: {"resource": NAME, "name": "THEME", "value": "x"},
    PLACE_PATH: {"resource": NAME, "name": "made-up-file", "value": "x"},
    RESTART_PATH: {"resource": NAME, "ask_id": "0b6f2c1e-made-up-ask"},
    MIGRATE_PATH: MIGRATION,
}


def _half_done(moving, act, fails):
    moving.coolify.failing.add(fails)
    assert act().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()


@pytest.mark.parametrize("way", ["there", "back"])
@pytest.mark.parametrize("path", ASKS)
def test_an_ask_that_would_change_the_app_is_couldnt_check_until_its_done(moving, path, way, capfd):
    act = moving.move
    if way == "back":
        act = moving.moved().put_back
    _half_done(moving, act, ("POST", "stop"))
    before = moving.everything(), list(moving.docker.builds)
    capfd.readouterr()
    assert moving.running.ask(path, ASKS[path]) == (503, b"")
    assert log_lines(capfd.readouterr())[-1]["reason"] == UNDER_WAY
    assert (moving.everything(), moving.docker.builds) == before
    assert act().answer is Answer.PASSED


def test_another_apps_asks_go_on_meanwhile(moving):
    _half_done(moving, moving.move, ("POST", "stop"))
    asked = {"resource": OTHERS_NAME, "commit": OTHER_COMMIT}
    assert moving.running.ask(DEPLOY_PATH, asked, client="client-b")[0] == 202
    assert moving.coolify.started[-1] == (OTHERS, OTHER_COMMIT)


def test_a_half_done_move_gives_no_client_anothers_logs(moving):
    _half_done(moving, moving.move, ("POST", "deploy"))
    asked = {"resource": OTHERS_NAME, LINES_KEY: 2}
    assert moving.running.ask(LOGS_PATH, asked)[0] == 403


def test_what_is_asked_after_the_move_reaches_the_new_application(moving):
    moving.coolify.variables[OLD] = [
        each for each in moving.coolify.variables[OLD] if each["key"] != "EMPTY"
    ]
    moving.moved()
    new, started = moving.new, len(moving.coolify.started)
    asked = MIGRATION | {"commit": OTHER_COMMIT}
    status, reply = until_done(moving.running, MIGRATE_PATH, asked)
    assert (status, json.loads(reply)["exit_code"]) == (200, 0)
    assert moving.running.ask(DEPLOY_PATH, ASKS[DEPLOY_PATH])[0] == 202
    assert moving.running.ask(SET_PATH, ASKS[SET_PATH])[0] == 200
    assert moving.running.ask(RESTART_PATH, ASKS[RESTART_PATH])[0] == 202
    moving.waits(1)
    moving.waits(1)
    assert moving.built == [COMMIT, OTHER_COMMIT]
    assert moving.coolify.started[started:] == [(new, OTHER_COMMIT)] * 2
    assert moving.values(new)["THEME"] == "x"
    assert (moving.runs_of(new), moving.runs_of(OLD)) == ([OTHER_COMMIT], [])
    assert moving.serving(SITES[1]) == [new]


def test_what_is_asked_after_the_way_back_reaches_the_old_application(moving):
    moving.moved()
    assert moving.put_back().answer is Answer.PASSED
    assert moving.running.ask(DEPLOY_PATH, ASKS[DEPLOY_PATH])[0] == 202
    assert moving.coolify.started[-1] == (OLD, OTHER_COMMIT)


def test_a_move_doesnt_start_while_an_ask_of_the_app_goes_on(moving):
    journal = moving.running.launches.journal
    with at_rest(journal, "client-a", NAME):
        assert "an ask of the app is under way" in moving.refused(Answer.COULDNT_CHECK)
    assert moving.move().answer is Answer.PASSED


def test_two_asks_of_the_app_go_on_beside_each_other(moving):
    journal, entered = moving.running.launches.journal, threading.Event()

    def asks():
        with at_rest(journal, "client-a", NAME):
            entered.set()

    with at_rest(journal, "client-a", NAME):
        beside = threading.Thread(target=asks, daemon=True)
        beside.start()
        assert entered.wait(5)
    beside.join(5)


def test_the_clients_share_holds_both_applications_until_the_move_is_done(moving):
    ask = start_body(cpu_millicores=4000 - 1000 - 250, memory_mib=256)
    _half_done(moving, moving.move, ("POST", "stop"))
    assert moving.running.ask(START_PATH, ask)[0] == 503
    assert moving.move().answer is Answer.PASSED
    assert moving.running.ask(START_PATH, ask)[0] == 200


def test_a_create_of_the_apps_own_name_answers_that_its_there_and_makes_none(moving):
    moving.moved()
    body = app_body(resource=NAME, domains=[SITES[0]])
    assert moving.running.ask(CREATE_APP_PATH, body)[0] == 200
    assert moving.created()["uuid"] == moving.new
