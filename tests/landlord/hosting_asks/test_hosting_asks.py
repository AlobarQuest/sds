"""The restart and the logs, against the fake hosting: a restart asks the hosting to restart the
one app the name stands for; the logs are the last lines of the one app's or database's container,
within the landlord's caps on lines and bytes. A hosting that fails is couldn't check."""

import json

import pytest

from sds.identity_and_secrets.landlord_logs import LOGS_PATH
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from tests.landlord.conftest import log_lines
from tests.landlord.hosting_asks.conftest import ASK_ID, CAPS, logs_body, restart_body


def test_a_restart_restarts_the_one_app_and_echoes_the_ask(hosted):
    status, reply = hosted.ask(RESTART_PATH, restart_body())
    assert (status, json.loads(reply)) == (202, {"resource": "a-web-app", "ask_id": ASK_ID})
    assert hosted.hosting.restarted == ["appuuida1"]


def test_the_logs_are_the_apps_last_lines(hosted):
    hosted.hosting.logs = "one\ntwo\nthree\n"
    status, reply = hosted.ask(LOGS_PATH, logs_body(lines=2))
    assert (status, json.loads(reply)) == (200, {"resource": "a-web-app", "logs": "two\nthree"})
    assert hosted.hosting.logs_read == [("appuuida1", 2)]


def test_the_logs_of_a_database_the_landlord_created(hosted):
    hosted.hosting.logs = "database ready\n"
    status, reply = hosted.ask(LOGS_PATH, logs_body(resource="a-database"))
    assert (status, json.loads(reply)["logs"]) == (200, "database ready")
    assert hosted.hosting.logs_read == [("dbuuida1", 2)]


def test_lines_past_the_landlords_cap_are_asked_and_given_at_the_cap(hosted):
    hosted.hosting.logs = "".join(f"line {n}\n" for n in range(10))
    status, reply = hosted.ask(LOGS_PATH, logs_body(lines=50))
    assert json.loads(reply)["logs"] == "line 7\nline 8\nline 9"
    assert hosted.hosting.logs_read == [("appuuida1", CAPS.most_lines)]


def test_logs_past_the_landlords_cap_on_bytes_keep_their_last_whole_lines(hosted):
    hosted.hosting.logs = "a" * 40 + "\n" + "b" * 30 + "\n" + "c" * 20 + "\n"
    logs = json.loads(hosted.ask(LOGS_PATH, logs_body(lines=3))[1])["logs"]
    assert logs == "b" * 30 + "\n" + "c" * 20


def test_one_line_past_the_cap_on_bytes_keeps_its_end(hosted):
    hosted.hosting.logs = "x" * 100 + "end"
    logs = json.loads(hosted.ask(LOGS_PATH, logs_body(lines=1))[1])["logs"]
    assert len(logs.encode()) <= CAPS.most_bytes
    assert logs.endswith("end")


def test_logs_cut_inside_a_character_hold_no_part_of_it(hosted):
    hosted.hosting.logs = "é" * 100
    logs = json.loads(hosted.ask(LOGS_PATH, logs_body(lines=1))[1])["logs"]
    assert set(logs) == {"é"}
    assert len(logs.encode()) <= CAPS.most_bytes


@pytest.mark.parametrize(
    "path, body",
    [(RESTART_PATH, restart_body()), (LOGS_PATH, logs_body())],
)
def test_a_hosting_that_fails_is_couldnt_check_with_its_reason_logged(hosted, capsys, path, body):
    hosted.hosting.failing = True
    status, reply = hosted.ask(path, body)
    assert (status, reply) == (503, b"")
    [line] = [each for each in log_lines(capsys.readouterr()) if each.get("path") == path]
    assert line["reason"]
    assert line["resource"] == "a-web-app"


def test_blank_lines_at_the_end_never_cut_the_logs_to_nothing(hosted):
    hosted.hosting.logs = "x" * 100 + "end\n\n"
    logs = json.loads(hosted.ask(LOGS_PATH, logs_body(lines=3))[1])["logs"]
    assert logs.endswith("end")
    assert len(logs.encode()) <= CAPS.most_bytes
