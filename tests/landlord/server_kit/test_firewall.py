"""D-161's and D-164's firewall rules: `deploy/server/firewall.sh`, run for real against a fake
iptables on its PATH, which keeps each chain's rules in a file; and the boot service that runs
it."""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
from kit_networks import BOOT_SERVICE

from sds.landlord.launch_network import NOT_PUBLIC
from tests.landlord.server_kit.conftest import KIT

RANGE, LAUNCHES = "10.240.0.0/16", "10.240.0.0/17"
REFUSED = tuple(str(each) for each in NOT_PUBLIC)
GIVEN = (RANGE, LAUNCHES, *REFUSED)
NEW = "-m conntrack --ctstate NEW -m comment --comment sds-d161"
SERVERS_OWN = f"-A PREROUTING -s {RANGE} -m addrtype --dst-type LOCAL {NEW} -j DROP"
PRIVATE = [f"-A PREROUTING -s {LAUNCHES} -d {each} {NEW} -j DROP" for each in REFUSED]
OLDER = f"-A INPUT -s {RANGE} -m addrtype --dst-type LOCAL {NEW} -j REJECT"
SOMEBODY_ELSES = "-A PREROUTING -s 172.16.0.0/12 -j ACCEPT"

FAKE_IPTABLES = (
    f"""#!{sys.executable} -I
import os, pathlib, sys
"""
    + r"""
folder = pathlib.Path(os.environ["FAKE"])
given = sys.argv[1:]
with (folder / "calls").open("a") as calls:
    calls.write(" ".join(given) + "\n")
assert given.pop(0) == "-w"
table = "filter"
if given[0] == "-t":
    table = given[1]
    given = given[2:]
what, chain, *rule = given
if os.environ.get("FAILS") == what:
    sys.exit(4)
kept = folder / f"{table}.{chain}"
rules = kept.read_text().splitlines() if kept.exists() else []
line = " ".join(["-A", chain, *(rule[1:] if what == "-I" else rule)])
if what == "-S":
    print("\n".join([f"-P {chain} ACCEPT", *rules]))
elif what == "-C":
    sys.exit(0 if line in rules else 1)
elif what == "-I" and not os.environ.get("DOES_NOTHING"):
    rules.insert(int(rule[0]) - 1, line)
elif what == "-D":
    rules.remove(line)
kept.write_text("".join(f"{each}\n" for each in rules))
"""
)


@dataclass
class Ran:
    code: int
    line: dict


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
        [line] = done.stdout.splitlines()
        return Ran(done.returncode, json.loads(line))

    def holds(self, chain: str, *rules: str) -> None:
        (self.folder / chain).write_text("".join(f"{each}\n" for each in rules))

    def rules(self, chain: str) -> list[str]:
        kept = self.folder / chain
        return kept.read_text().splitlines() if kept.exists() else []

    def changes(self) -> list[str]:
        calls = (self.folder / "calls").read_text().splitlines()
        return [each for each in calls if " -I " in each or " -D " in each]


@pytest.fixture
def fakes(tmp_path):
    folder = tmp_path / "fake"
    (folder / "bin").mkdir(parents=True)
    (folder / "bin" / "iptables").write_text(FAKE_IPTABLES)
    (folder / "bin" / "iptables").chmod(0o755)
    return Fakes(folder)


def test_the_rules_go_where_a_published_port_still_has_the_servers_address(fakes):
    fakes.holds("mangle.PREROUTING", SOMEBODY_ELSES)
    ran = fakes.run(*GIVEN)
    assert (ran.code, ran.line) == (
        0,
        {"step": "firewall", "range": RANGE, "changed": True, "answer": "passed"},
    )
    held = fakes.rules("mangle.PREROUTING")
    assert sorted(held[:-1]) == sorted([SERVERS_OWN, *PRIVATE])
    assert held[-1] == SOMEBODY_ELSES
    assert fakes.rules("filter.INPUT") == []


def test_a_launch_is_refused_private_shared_link_local_and_metadata_addresses():
    assert set(REFUSED) == {
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "169.254.0.0/16",
    }


def test_a_second_run_changes_nothing(fakes):
    fakes.run(*GIVEN)
    before = fakes.changes()
    ran = fakes.run(*GIVEN)
    assert (ran.code, ran.line["changed"]) == (0, False)
    assert fakes.changes() == before


def test_the_older_input_rule_is_taken_out_once_the_new_ones_are_in(fakes):
    fakes.holds("filter.INPUT", "-A INPUT -i lo -j ACCEPT", OLDER)
    ran = fakes.run(*GIVEN)
    assert (ran.code, ran.line["changed"]) == (0, True)
    assert fakes.rules("filter.INPUT") == ["-A INPUT -i lo -j ACCEPT"]
    assert " -D INPUT " in fakes.changes()[-1]
    assert not any(" -D " in each for each in fakes.changes()[:-1])


def test_rules_for_another_range_are_replaced_and_nobody_elses_is_touched(fakes):
    fakes.run(*(each.replace("10.240.", "10.250.") for each in GIVEN))
    fakes.holds("mangle.PREROUTING", *fakes.rules("mangle.PREROUTING"), SOMEBODY_ELSES)
    assert fakes.run(*GIVEN).code == 0
    held = fakes.rules("mangle.PREROUTING")
    assert sorted(held) == sorted([SERVERS_OWN, *PRIVATE, SOMEBODY_ELSES])


def test_the_check_alone_changes_nothing_and_says_what_is_wrong(fakes):
    ran = fakes.run("--check", *GIVEN)
    assert (ran.code, ran.line["answer"]) == (1, "failed")
    assert "isn't in place" in ran.line["reason"]
    assert fakes.changes() == []
    fakes.run(*GIVEN)
    assert fakes.run("--check", *GIVEN).code == 0
    fakes.holds("filter.INPUT", OLDER)
    ran = fakes.run("--check", *GIVEN)
    assert (ran.code, "older rule" in ran.line["reason"]) == (1, True)
    assert fakes.rules("filter.INPUT") == [OLDER]


@pytest.mark.parametrize("given", ["10.240.0.0", "10.240.0.0/40", "10.240.0.0/16; true", "", "x"])
@pytest.mark.parametrize("which", [0, 1, 2])
def test_a_range_of_another_shape_is_couldnt_check_and_changes_nothing(fakes, given, which):
    ranges = [*GIVEN[:which], given, *GIVEN[which + 1 :]]
    ran = fakes.run(*ranges)
    assert (ran.code, ran.line["answer"]) == (3, "couldn't check")
    assert not (fakes.folder / "calls").exists()


def test_too_few_ranges_are_couldnt_check(fakes):
    assert fakes.run(RANGE, LAUNCHES).code == 3


@pytest.mark.parametrize("fails", ["-C", "-S"])
def test_a_read_that_errors_is_couldnt_check(fakes, fails):
    ran = fakes.run(*GIVEN, FAILS=fails)
    assert (ran.code, ran.line["answer"]) == (3, "couldn't check")


def test_an_insert_that_fails_is_failed(fakes):
    ran = fakes.run(*GIVEN, FAILS="-I")
    assert (ran.code, ran.line["answer"]) == (1, "failed")


def test_an_older_rule_that_cant_be_taken_out_is_failed(fakes):
    fakes.holds("filter.INPUT", OLDER)
    assert fakes.run(*GIVEN, FAILS="-D").code == 1


def test_an_insert_the_check_doesnt_find_is_failed(fakes):
    ran = fakes.run(*GIVEN, DOES_NOTHING="1")
    assert (ran.code, ran.line["answer"]) == (1, "failed")


def test_no_iptables_is_couldnt_check(fakes):
    (fakes.folder / "bin" / "iptables").unlink()
    ran = fakes.run(*GIVEN, PATH=str(fakes.folder / "bin"))
    assert (ran.code, ran.line["answer"]) == (3, "couldn't check")


def test_the_boot_service_runs_the_script_before_docker_on_the_settings_ranges(world):
    world.run()
    service = (world.kit.root / "etc/systemd/system/sds-firewall.service").read_text()
    script = world.kit.root / "usr/local/lib/sds/firewall.sh"
    assert script.read_text() == (KIT / "firewall.sh").read_text()
    ranges = " ".join(GIVEN)
    assert f"ExecStart=/bin/bash /usr/local/lib/sds/firewall.sh {ranges}\n" in service
    assert "Before=docker.service\n" in service and "WantedBy=multi-user.target\n" in service
    # Docker is only ordered after it, never made to need it; and it's tried again until it works.
    assert "RequiredBy" not in service and "Restart=on-failure\n" in service
    assert "RemainAfterExit=yes\n" in service


def test_the_boot_service_is_enabled_and_active_once_installed(world):
    world.run()
    assert BOOT_SERVICE in world.server.enabled & world.server.active
    assert world.run()[2] == []


def test_a_boot_service_that_isnt_active_is_started_again(world):
    world.run()
    world.server.active.remove(BOOT_SERVICE)
    code, lines, changes = world.run()
    assert (code, changes) == (0, [f"systemctl restart {BOOT_SERVICE}"])
    assert lines[-1]["changed"] == ["firewall"]
    assert BOOT_SERVICE in world.server.active


def test_a_changed_boot_service_is_started_again_on_its_new_ranges(world):
    world.run()
    path = world.kit.root / "etc/systemd/system/sds-firewall.service"
    path.write_text("an older one")
    assert world.run()[2] == ["systemctl daemon-reload", f"systemctl restart {BOOT_SERVICE}"]


def test_a_rule_the_server_refuses_stops_the_run_with_its_reason(world):
    world.server.failing.add("firewall")
    code, lines, _ = world.run()
    assert (code, lines[-2]["reason"]) == (1, "iptables refused a rule")
    assert not any(name.startswith("sds-") for name in world.server.networks_)
