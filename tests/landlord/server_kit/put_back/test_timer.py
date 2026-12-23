"""The put-back pass's timer, its pause, its lock, and what `kit.py --check` says of them."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from kit import main
from kit_derived import read_settings
from kit_lock import held
from kit_timer import SERVICE, TIMER, service, timer, timer_checks

from sds.checks.result import Answer
from sds.landlord.vendors import VendorFailed
from tests.landlord.server_kit.put_back.test_rule_21 import INSTANCE

SERVICES = "etc/systemd/system"
LOCK = "sds-kit.lock"


def checks(world):
    return {each.check: each for each in timer_checks(world.fresh())}


def answers(world):
    return [each.answer.value for each in timer_checks(world.fresh())]


def test_a_run_installs_one_timer_and_another_run_leaves_it(whole):
    folder = whole.kit.root / SERVICES
    names = {SERVICE, TIMER, "sds-firewall.service"}
    assert {path.name for path in folder.iterdir()} == names
    assert TIMER in whole.server.enabled & whole.server.active
    given = (folder / SERVICE).read_text()
    assert "Type=oneshot\n" in given and "TimeoutStartSec=150\n" in given
    assert f'put_back.py" "{whole.kit.settings.file}"\n' in given
    assert (folder / TIMER).read_text() == timer(60)
    assert whole.run()[2] == []
    assert {path.name for path in folder.iterdir()} == names


def test_another_time_between_passes_changes_the_one_timer(whole, changed_settings):
    path = changed_settings(("[server]\n", "[server]\nput_back_every = 300\n"), optional=True)
    whole.kit.settings = read_settings(path)
    assert whole.run()[2] == ["systemctl daemon-reload", f"systemctl restart {TIMER}"]
    assert (whole.kit.root / SERVICES / TIMER).read_text() == timer(300)


def test_a_timer_that_was_turned_off_is_turned_on(whole):
    whole.server.active.remove(TIMER)
    whole.server.enabled.remove(TIMER)
    assert whole.run()[2] == [f"systemctl enable {TIMER}", f"systemctl restart {TIMER}"]


def test_a_path_systemd_would_read_another_way_is_quoted(tmp_path):
    assert '"/made up/100%%/a$$b.toml"\n' in service(tmp_path / "/made up/100%/a$b.toml")


def test_a_paused_pass_does_nothing_until_its_resumed(whole):
    assert whole.put_back("--pause")[0] == 0
    box = whole.redeploy(INSTANCE)
    code, line, changes = whole.put_back()
    assert (code, changes, box.files) == (3, [], {}) and "paused" in line["reason"]
    assert "--resume" in whole.run()[1][-1]["person"]
    whole.redeploy(INSTANCE)
    assert whole.put_back("--resume")[0] == 0
    assert whole.put_back()[1]["said"] == "put back"


def test_a_pause_isnt_said_to_hold_while_a_pass_goes_on(whole):
    with held(whole.kit.root / LOCK):
        code, line, _ = whole.put_back("--pause")
    assert code == 3 and "paused from now on" in line["reason"]
    # It still holds from now on.
    assert "paused" in whole.put_back()[1]["reason"]


def test_a_pass_gives_way_while_the_kit_has_the_lock(whole):
    box = whole.redeploy(INSTANCE)
    with held(whole.kit.root / LOCK):
        code, line, changes = whole.put_back()
    assert (code, changes, box.files) == (3, [], {}) and "gave way" in line["reason"]


def test_a_run_of_the_kit_waits_for_a_pass_to_end_but_not_for_ever(whole, monkeypatch):
    lock, path = whole.kit.root / LOCK, [str(whole.kit.settings.file)]
    going = held(lock)
    going.__enter__()
    assert main(path, lambda _: whole.fresh(), lambda: 0, lock, wait=0) == 3
    # The pass ends while the run waits.
    monkeypatch.setattr("kit_lock.time.sleep", lambda _: going.__exit__(None, None, None))
    assert main(path, lambda _: whole.fresh(), lambda: 0, lock, wait=30) == 0


def test_the_check_passes_after_a_pass_and_says_what_the_last_one_said(whole):
    assert answers(whole) == ["passed", "passed", "couldn't check"]
    whole.put_back()
    assert answers(whole) == ["passed", "passed", "passed"]
    whole.server.boxes[INSTANCE].stopped = True
    whole.put_back()
    last = checks(whole)["last put-back pass"]
    assert last.answer.value == "couldn't check" and "is stopped" in last.reason


def test_the_check_fails_a_timer_thats_off_or_isnt_the_settings_own(whole):
    whole.put_back()
    whole.server.active.remove(TIMER)
    assert answers(whole)[0] == "failed"
    whole.server.active.add(TIMER)
    (whole.kit.root / SERVICES / TIMER).write_text("an older one")
    assert answers(whole)[0] == "failed"


def test_the_check_says_a_pause(whole):
    whole.put_back()
    whole.put_back("--pause")
    pause = checks(whole)["put-back pause"]
    assert pause.answer.value == "failed" and "--resume" in pause.reason


def test_the_check_fails_a_last_pass_thats_too_old(whole):
    whole.put_back()
    whole.kit.clock = lambda: datetime.now(UTC) + timedelta(minutes=10)
    last = checks(whole)["last put-back pass"]
    assert last.answer.value == "failed" and "journalctl" in last.reason


@pytest.mark.parametrize("text", ["", "[]", '{"finished": "now"}', '{"answer": "passed"}'])
def test_a_last_pass_that_cant_be_read_is_couldnt_check(whole, text):
    (whole.kit.root / "opt/sds/put-back.last.json").write_text(text)
    assert answers(whole)[2] == "couldn't check"


def test_refused_settings_are_named_and_nothing_is_done(whole, changed_settings, capsys):
    path = changed_settings(("probe_port = 22", "probe_port = 0"))
    code, line, changes = whole.put_back(str(path))
    assert (code, changes) == (1, [])
    assert json.dumps(line["problems"]) == '["server.probe_port: it\'s of the wrong shape"]'


@pytest.mark.parametrize("stopped_at", ["daemon-reload", "restart"])
def test_a_run_that_stopped_before_systemd_took_the_new_timer_is_finished_by_the_next(
    whole, changed_settings, stopped_at
):
    path = changed_settings(("[server]\n", "[server]\nput_back_every = 300\n"), optional=True)
    whole.kit.settings = read_settings(path)
    ran = whole.server.run

    def stops(command, given=None):
        if command[:2] == ["systemctl", stopped_at]:
            raise VendorFailed("made up")
        return ran(command, given)

    whole.server.run = stops
    assert whole.run()[0] == 3
    whole.server.run = ran
    assert checks(whole)["put-back timer"].answer is Answer.FAILED
    assert whole.run()[2] == ["systemctl daemon-reload", f"systemctl restart {TIMER}"]
    assert checks(whole)["put-back timer"].answer is Answer.PASSED
    assert whole.run()[2] == []
