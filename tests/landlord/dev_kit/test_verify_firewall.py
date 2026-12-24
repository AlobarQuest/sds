"""`verify.py --firewall`: what the server kit installed, read under a made-up root, with each
command answered by a fake. It changes nothing."""

import json
import subprocess

import pytest
from kit_networks import BOOT_SERVICE, SCRIPT, SCRIPTS_FOLDER, SERVICES_FOLDER, boot_service

from tests.landlord.dev_kit.conftest import KIT
from tests.landlord.dev_kit.test_verify import verify

RANGES = ("10.240.0.0/16", "10.240.0.0/17", "10.240.250.0/24", "169.254.0.0/16", "10.0.0.0/8")
# An iptables where every rule is in place but one whose words hold `$MISSING`.
IPTABLES = """#!/bin/bash
case " $* " in
  *" -C "*"$MISSING"*) exit 1 ;;
  *" -I "* | *" -D "*) exit 9 ;;
esac
"""


@pytest.fixture
def installed(tmp_path):
    """A server's root with the firewall as the kit installs it."""
    for folder, name, text in (
        (SCRIPTS_FOLDER, SCRIPT, (KIT.parent / "server" / SCRIPT).read_text()),
        (SERVICES_FOLDER, BOOT_SERVICE, boot_service(RANGES)),
    ):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / name).write_text(text)
    return tmp_path


def checked(capsys, root, **codes):
    """The exit code, each part's answer, and the commands run, each exiting as `codes` says."""
    ran = []

    def run(command):
        ran.append(command)
        return codes.get(command[1].replace("-", "_") if command[0] == "systemctl" else "check", 0)

    code = verify.main(["--firewall"], root=root, run=run)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return code, {line["firewall"]: line["answer"] for line in lines[:-1]}, ran


def test_a_firewall_as_the_kit_installs_it_is_passed_and_only_looked_at(installed, capsys):
    code, parts, ran = checked(capsys, installed)
    assert (code, set(parts.values())) == (0, {"passed"})
    assert ran[-1][2:] == ["--check", *RANGES]
    assert {command[1] for command in ran[:-1]} == {"is-enabled", "is-active"}


@pytest.mark.parametrize(
    ("codes", "part", "answer", "code"),
    [
        ({"is_enabled": 1}, "enabled at boot", "failed", 1),
        ({"is_active": 3}, "active", "failed", 1),
        ({"check": 1}, "the rules", "failed", 1),
        ({"check": 3}, "the rules", "couldn't check", 3),
        ({"check": 127}, "the rules", "couldn't check", 3),
    ],
)
def test_each_part_that_isnt_right_is_named(installed, capsys, codes, part, answer, code):
    found, parts, _ = checked(capsys, installed, **codes)
    assert (found, parts[part]) == (code, answer)


def test_another_script_or_a_service_with_no_ranges_is_failed(installed, capsys):
    (installed / SCRIPTS_FOLDER / SCRIPT).write_text("another")
    (installed / SERVICES_FOLDER / BOOT_SERVICE).write_text("another")
    code, parts, _ = checked(capsys, installed)
    assert (code, parts["the installed script"], parts["the rules"]) == (1, "failed", "failed")


def test_a_failed_part_outranks_one_that_couldnt_be_checked(installed, capsys):
    (installed / SCRIPTS_FOLDER / SCRIPT).write_text("another")
    code, parts, _ = checked(capsys, installed, check=3)
    assert (code, parts["the rules"]) == (1, "couldn't check")


def test_nothing_installed_is_couldnt_check(tmp_path, capsys):
    assert checked(capsys, tmp_path)[0] == 3


def test_a_command_that_cant_be_run_is_couldnt_check(installed, capsys):
    def run(command):
        raise subprocess.TimeoutExpired(command, 60)

    assert verify.main(["--firewall"], root=installed, run=run) == 3


@pytest.mark.parametrize(
    ("missing", "answer", "code"),
    [
        ("no rule has this", "passed", 0),
        ("-s 10.240.0.0/16 -d 169.254.0.0/16 ", "failed", 1),
        ("-s 10.240.250.0/24 -d 10.0.0.0/8 -m iprange ! --dst-range ", "failed", 1),
        ("-s 10.240.0.0/17 -d 10.0.0.0/8 ", "failed", 1),
    ],
)
def test_the_installed_script_itself_finds_a_missing_rule(
    installed, capsys, monkeypatch, missing, answer, code
):
    folder = installed / "bin"
    folder.mkdir()
    (folder / "iptables").write_text(IPTABLES)
    (folder / "iptables").chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    monkeypatch.setenv("MISSING", missing)

    def run(command):
        return 0 if command[0] == "systemctl" else verify.exit_code(command)

    assert verify.main(["--firewall"], root=installed, run=run) == code
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert {each.get("firewall"): each["answer"] for each in lines}["the rules"] == answer
