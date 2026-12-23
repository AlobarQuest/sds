"""`--check` says whether the landlord's own state is backed up, by the landlord's own health: with
none set it says so, and never that it passed. A run isn't stopped by it, since its bucket is made
after the first one."""

import subprocess
import sys

import pytest
from kit import check
from kit_landlord import HEALTHS_ANSWER, STATES_BACKUP

from tests.landlord.server_kit.test_the_run import said


def _checked(world, capsys):
    world.server.changes.clear()
    capsys.readouterr()
    code = check(world.fresh())
    assert world.server.changes == []
    return code, {line.get("step"): line for line in said(capsys)}[STATES_BACKUP]


@pytest.mark.parametrize(
    ("health", "answer", "reason", "exits"),
    [
        ("passed", "passed", "", 0),
        ("no backup", "failed", "has no backup", 1),
        ("failed", "failed", "no recent copy", 1),
        ("couldn't check", "couldn't check", "doesn't say", 3),
        ("", "couldn't check", "doesn't say", 3),
        ("made up", "couldn't check", "doesn't say", 3),
    ],
)
def test_the_check_says_what_the_landlords_health_does(
    world, capsys, health, answer, reason, exits
):
    world.run()
    world.put_back()
    world.server.states_backup = health
    code, line = _checked(world, capsys)
    assert (code, line["answer"]) == (exits, answer)
    assert reason in line.get("reason", "")


def test_a_landlord_that_cant_be_asked_is_couldnt_check(world, capsys):
    world.run()
    world.server.failing.add("health")
    assert _checked(world, capsys)[1]["answer"] == "couldn't check"


def test_a_run_isnt_stopped_by_a_state_with_no_backup(world):
    world.server.states_backup = "no backup"
    assert world.run()[0] == 0


def test_the_checks_script_reads_the_states_answer_from_a_real_landlords_health(landlord):
    address = f"http://127.0.0.1:{landlord.port}/health/ready"
    asked = [sys.executable, "-c", HEALTHS_ANSWER, address, "state_backup"]
    ran = subprocess.run(asked, capture_output=True)
    assert (ran.returncode, ran.stdout.decode().strip()) == (0, "no backup")
