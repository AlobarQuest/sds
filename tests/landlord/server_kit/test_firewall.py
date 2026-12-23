"""D-161's firewall rule: `deploy/server/firewall.sh`, run for real against a fake iptables on its
PATH, which writes each call it gets to `calls`; and the boot service that runs it."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.landlord.server_kit.conftest import KIT

RANGE = "10.240.0.0/16"
RULE = (
    f"INPUT -s {RANGE} -m addrtype --dst-type LOCAL -m conntrack --ctstate NEW"
    " -m comment --comment sds-d161 -j REJECT"
)


FAKE_IPTABLES = r"""#!/bin/bash
echo "iptables $*" >> "$FAKE/calls"
case "$*" in
  *" -C "*)
    if [ -n "$CHECK_EXIT" ]; then exit "$CHECK_EXIT"; fi
    [ -f "$FAKE/rule" ] && exit 0
    exit 1 ;;
  *" -I "*)
    if [ -n "$INSERT_EXIT" ]; then exit "$INSERT_EXIT"; fi
    echo "$*" > "$FAKE/inserted"
    [ -n "$INSERT_DOES_NOTHING" ] || touch "$FAKE/rule"
    exit 0 ;;
esac
exit 2
"""


@dataclass
class Ran:
    code: int
    lines: list[dict]
    calls: list[str]


@dataclass
class Fakes:
    folder: Path

    def run(self, *arguments: str, **environment: str) -> Ran:
        done = subprocess.run(
            ["/bin/bash", str(KIT / "firewall.sh"), *arguments],
            capture_output=True,
            text=True,
            env={"PATH": f"{self.folder / 'bin'}:/usr/bin:/bin", "FAKE": str(self.folder)}
            | environment,
            timeout=30,
        )
        calls = self.folder / "calls"
        return Ran(
            done.returncode,
            [json.loads(line) for line in done.stdout.splitlines()],
            calls.read_text().splitlines() if calls.exists() else [],
        )


@pytest.fixture
def fakes(tmp_path):
    folder = tmp_path / "fake"
    (folder / "bin").mkdir(parents=True)
    (folder / "bin" / "iptables").write_text(FAKE_IPTABLES)
    (folder / "bin" / "iptables").chmod(0o755)
    return Fakes(folder)


def test_a_missing_rule_is_put_first_in_input_and_checked_again(fakes):
    ran = fakes.run(RANGE)
    assert ran.code == 0
    assert ran.calls == [
        f"iptables -w -C {RULE}",
        f"iptables -w -I {RULE.replace('INPUT', 'INPUT 1', 1)}",
        f"iptables -w -C {RULE}",
    ]
    assert ran.lines[-1] == {
        "step": "firewall",
        "range": RANGE,
        "changed": True,
        "answer": "passed",
    }


def test_a_rule_in_place_is_left_as_it_is(fakes):
    (fakes.folder / "rule").touch()
    ran = fakes.run(RANGE)
    assert ran.code == 0
    assert ran.calls == [f"iptables -w -C {RULE}"]
    assert ran.lines[-1]["changed"] is False
    assert ran.lines[-1]["answer"] == "passed"


@pytest.mark.parametrize("given", ["10.240.0.0", "10.240.0.0/40", "10.240.0.0/16; true", "", "x"])
def test_a_range_of_another_shape_is_couldnt_check_and_changes_nothing(fakes, given):
    ran = fakes.run(given)
    assert ran.code == 3
    assert ran.calls == []
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_a_check_that_errors_is_couldnt_check_and_changes_nothing(fakes):
    ran = fakes.run(RANGE, CHECK_EXIT="4")
    assert ran.code == 3
    assert not any(" -I " in call for call in ran.calls)
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_an_insert_that_fails_is_failed(fakes):
    ran = fakes.run(RANGE, INSERT_EXIT="1")
    assert ran.code == 1
    assert ran.lines[-1]["answer"] == "failed"


def test_an_insert_the_check_doesnt_find_is_failed(fakes):
    ran = fakes.run(RANGE, INSERT_DOES_NOTHING="1")
    assert ran.code == 1
    assert ran.lines[-1]["answer"] == "failed"


def test_no_iptables_is_couldnt_check(fakes):
    (fakes.folder / "bin" / "iptables").unlink()
    ran = fakes.run(RANGE, PATH=str(fakes.folder / "bin"))
    assert ran.code == 3
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_the_boot_service_runs_the_script_before_docker_on_the_settings_range(world):
    world.run()
    service = (world.kit.root / "etc/systemd/system/sds-firewall.service").read_text()
    script = world.kit.root / "usr/local/lib/sds/firewall.sh"
    assert script.read_text() == (KIT / "firewall.sh").read_text()
    assert f"ExecStart=/bin/bash /usr/local/lib/sds/firewall.sh {RANGE}\n" in service
    assert "Before=docker.service\n" in service and "WantedBy=multi-user.target\n" in service
    assert world.server.enabled


def test_a_rule_the_server_refuses_stops_the_run_with_its_reason(world):
    world.server.failing.add("firewall")
    code, lines, _ = world.run()
    assert (code, lines[-2]["reason"]) == (1, "iptables refused the rule")
    assert not any(name.startswith("sds-") for name in world.server.networks_)
