"""The firewall's rules for the clients' networks, D-161's and D-164's among them:
`deploy/server/firewall.sh`, run for real against a fake iptables on its PATH, which keeps each
chain's rules in a file; and the boot service that runs it."""

import json
import subprocess
import sys
from dataclasses import dataclass
from ipaddress import IPv4Address, ip_network
from pathlib import Path

import pytest
from kit_networks import BOOT_SERVICE

from sds.landlord.launch_network import LINK_LOCAL, NOT_PUBLIC, PRIVATE
from tests.landlord.server_kit.conftest import KIT

RANGE, LAUNCHES, APPS = "10.240.0.0/16", "10.240.0.0/17", "10.240.250.0/24"
METADATA = str(LINK_LOCAL)
REFUSED = tuple(str(each) for each in PRIVATE)
GIVEN = (RANGE, LAUNCHES, APPS, METADATA, *REFUSED)
NEW = "-m conntrack --ctstate NEW -m comment --comment sds-d161"
SERVERS_OWN = f"-A PREROUTING -s {RANGE} -m addrtype --dst-type LOCAL {NEW} -j DROP"
NOT_LINK_LOCAL = f"-A PREROUTING -s {RANGE} -d {METADATA} {NEW} -j DROP"
OF_LAUNCHES = [f"-A PREROUTING -s {LAUNCHES} -d {each} {NEW} -j DROP" for each in REFUSED]
BUT_ITS_OWN = "-m iprange ! --dst-range 10.240.250.0-10.240.250.255"
OF_APPS = [f"-A PREROUTING -s {APPS} -d {each} {BUT_ITS_OWN} {NEW} -j DROP" for each in REFUSED]
RULES = [SERVERS_OWN, NOT_LINK_LOCAL, *OF_LAUNCHES, *OF_APPS]
# What an earlier kit's script put in place.
EARLIER = [
    SERVERS_OWN,
    *OF_LAUNCHES,
    f"-A PREROUTING -s {LAUNCHES} -d {METADATA} {NEW} -j DROP",
]
IN_MANGLE = ("mangle", "PREROUTING")
# An address in each range a launch is refused.
REFUSED_ADDRESSES = [str(each[5]) for each in NOT_PUBLIC]
APP, LAUNCH, INSTANCE, LANDLORDS = "10.240.250.5", "10.240.3.2", "10.240.251.5", "10.240.249.5"
OTHERS_APPS, OTHERS_APP = "10.240.240.0/24", "10.240.240.5"
OLDER = f"-A INPUT -s {RANGE} -m addrtype --dst-type LOCAL {NEW} -j REJECT"
SOMEBODY_ELSES = "-A PREROUTING -s 172.16.0.0/12 -j ACCEPT"

FAKE_IPTABLES = (
    f"""#!{sys.executable} -I
import json, os, pathlib, sys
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
elif what == "-I" and os.environ.get("REFUSES") == line:
    sys.exit(4)
elif what == "-I" and not os.environ.get("DOES_NOTHING"):
    rules.insert(int(rule[0]) - 1, line)
elif what == "-D":
    rules.remove(line)
kept.write_text("".join(f"{each}\n" for each in rules))
if what in ("-I", "-D"):
    with (folder / "history").open("a") as history:
        history.write(json.dumps([table, chain, rules]) + "\n")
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

    def last_call(self) -> str:
        return (self.folder / "calls").read_text().splitlines()[-1]

    def history(self) -> list[list[str]]:
        """What `mangle.PREROUTING` held after each change to it, in order."""
        changes = map(json.loads, (self.folder / "history").read_text().splitlines())
        return [rules for table, chain, rules in changes if (table, chain) == IN_MANGLE]


def insert_of(rule: str) -> str:
    """The call that puts `rule` in."""
    return rule.replace("-A PREROUTING ", "-w -t mangle -I PREROUTING 1 ")


def drops(rules, source, target):
    """Whether any of `rules` drops a new connection between the two, neither the server's own."""

    def matches(rule):
        words = rule.split()
        given = {word: words[words.index(word) + 1] for word in words if word[0] == "-"}
        if "--dst-type" in given or IPv4Address(source) not in ip_network(given["-s"]):
            return False
        if "--dst-range" in given:
            assert words[words.index("--dst-range") - 1] == "!"
            first, last = map(IPv4Address, given["--dst-range"].split("-"))
            if first <= IPv4Address(target) <= last:
                return False
        return IPv4Address(target) in ip_network(given["-d"])

    return any(matches(rule) for rule in rules)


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
    assert sorted(held[:-1]) == sorted(RULES)
    assert held[-1] == SOMEBODY_ELSES
    assert fakes.rules("filter.INPUT") == []


def test_a_launch_and_an_app_are_refused_private_shared_link_local_and_metadata_addresses():
    assert {str(each) for each in NOT_PUBLIC} == {
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "169.254.0.0/16",
    }


@pytest.mark.parametrize("source", [APP, LAUNCH, INSTANCE, LANDLORDS])
def test_no_client_network_reaches_a_link_local_address(fakes, source):
    fakes.run(*GIVEN)
    assert drops(fakes.rules("mangle.PREROUTING"), source, "169.254.169.254")


@pytest.mark.parametrize(
    ("source", "target", "dropped"),
    [
        (APP, "10.9.0.5", True),
        (APP, "172.17.0.2", True),
        (APP, "192.168.1.1", True),
        (APP, "100.100.100.100", True),
        # Its own subnet, to its two ends, and each side of it.
        (APP, "10.240.250.0", False),
        (APP, "10.240.250.254", False),
        (APP, "10.240.250.255", False),
        (APP, "10.240.249.255", True),
        (APP, "10.240.251.0", True),
        (APP, "8.8.8.8", False),
        (LAUNCH, "10.240.250.5", True),
        (LAUNCH, "8.8.8.8", False),
        (INSTANCE, "10.9.0.5", False),
        (LANDLORDS, "10.9.0.5", False),
    ],
)
def test_an_app_reaches_its_own_subnet_and_public_addresses_alone(fakes, source, target, dropped):
    fakes.run(*GIVEN)
    assert drops(fakes.rules("mangle.PREROUTING"), source, target) is dropped


@pytest.mark.parametrize(
    ("apps", "ends"),
    [
        ("10.240.128.0/17", "10.240.128.0-10.240.255.255"),
        ("10.240.250.16/28", "10.240.250.16-10.240.250.31"),
    ],
)
def test_the_exception_is_the_whole_of_the_apps_subnet_and_no_more(fakes, apps, ends):
    assert fakes.run(RANGE, LAUNCHES, apps, *GIVEN[3:]).code == 0
    found = [each for each in fakes.rules("mangle.PREROUTING") if "iprange" in each]
    assert len(found) == len(REFUSED)
    assert all(f"-s {apps} " in each and f"! --dst-range {ends} " in each for each in found)


@pytest.mark.parametrize(
    ("source", "target", "dropped"),
    [
        (APP, "10.240.250.7", False),
        (APP, "10.240.240.7", True),
        (OTHERS_APP, "10.240.240.7", False),
        (OTHERS_APP, "10.240.250.7", True),
        (OTHERS_APP, "10.240.241.5", True),
        (OTHERS_APP, "192.168.1.1", True),
        (OTHERS_APP, "169.254.169.254", True),
        (OTHERS_APP, "8.8.8.8", False),
        (LAUNCH, "10.240.240.7", True),
    ],
)
def test_each_clients_app_reaches_its_own_subnet_and_not_the_others(fakes, source, target, dropped):
    assert fakes.run(*GIVEN, OTHERS_APPS).code == 0
    assert drops(fakes.rules("mangle.PREROUTING"), source, target) is dropped


def test_a_second_client_adds_its_rules_with_no_gap_in_the_firsts(fakes):
    fakes.run(*GIVEN)
    before = len(fakes.history())
    assert fakes.run(*GIVEN, OTHERS_APPS).line["changed"] is True
    assert all(set(RULES) <= set(held) for held in fakes.history()[before:])
    assert fakes.run(*GIVEN, OTHERS_APPS).line["changed"] is False
    assert fakes.run("--check", *GIVEN, OTHERS_APPS).code == 0


def test_a_reserved_range_thats_a_whole_private_range_is_refused_and_is_no_clients(fakes):
    given = ("192.168.0.0/16", "192.168.0.0/17", "192.168.250.0/24", *GIVEN[3:])
    assert fakes.run(*given, "192.168.240.0/24").code == 0
    held = fakes.rules("mangle.PREROUTING")
    assert drops(held, "192.168.250.5", "192.168.240.5")
    assert not drops(held, "192.168.240.5", "192.168.240.7")
    assert drops(held, "192.168.3.2", "192.168.250.5")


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
    assert sorted(held) == sorted([*RULES, SOMEBODY_ELSES])


def test_an_earlier_kits_rules_are_replaced_with_no_gap(fakes):
    fakes.holds("mangle.PREROUTING", *EARLIER)
    ran = fakes.run(*GIVEN)
    assert (ran.code, ran.line["changed"]) == (0, True)
    assert sorted(fakes.rules("mangle.PREROUTING")) == sorted(RULES)
    kinds = [each.split()[3] for each in fakes.changes()]
    assert kinds == ["-I"] * (1 + len(OF_APPS)) + ["-D"]
    assert f"-s {LAUNCHES} -d {METADATA} " in fakes.changes()[-1]


def test_the_link_local_rule_is_the_last_one_put_in(fakes):
    assert fakes.run(*GIVEN).code == 0
    assert fakes.changes()[-1] == insert_of(NOT_LINK_LOCAL)
    assert len(fakes.changes()) == len(RULES)


@pytest.mark.parametrize("refused", RULES)
def test_a_rule_that_cant_be_put_in_stops_the_script_before_a_later_one(fakes, refused):
    ran = fakes.run(*GIVEN, REFUSES=refused)
    assert (ran.code, ran.line["reason"]) == (1, "iptables refused a rule")
    assert fakes.last_call() == insert_of(refused)
    assert NOT_LINK_LOCAL not in fakes.rules("mangle.PREROUTING")
    # A later run goes on from there, and the link-local rule is still the last.
    assert fakes.run(*GIVEN).code == 0
    assert fakes.changes()[-1] == insert_of(NOT_LINK_LOCAL)


def test_an_upgrade_refuses_all_it_did_before_at_every_step(fakes):
    fakes.holds("mangle.PREROUTING", *EARLIER)
    assert fakes.run(*GIVEN).code == 0
    steps = fakes.history()
    assert len(steps) == len(fakes.changes())
    for held in steps:
        assert SERVERS_OWN in held
        assert all(drops(held, LAUNCH, each) for each in REFUSED_ADDRESSES)
        # The new link-local rule never stands before the rest of the set does.
        assert NOT_LINK_LOCAL not in held or set(RULES) <= set(held)


@pytest.mark.parametrize("refused", [*OF_APPS, NOT_LINK_LOCAL])
def test_an_upgrade_that_stops_keeps_every_earlier_rule_and_is_failed(fakes, refused):
    fakes.holds("mangle.PREROUTING", *EARLIER)
    assert fakes.run(*GIVEN, REFUSES=refused).code == 1
    held = fakes.rules("mangle.PREROUTING")
    assert set(EARLIER) <= set(held) and NOT_LINK_LOCAL not in held
    assert fakes.run("--check", *GIVEN).line["reason"] == "a rule isn't in place"


def test_an_apps_rule_with_no_exception_or_another_is_replaced(fakes):
    fakes.run(*GIVEN)
    none = OF_APPS[0].replace(f"{BUT_ITS_OWN} ", "")
    another = OF_APPS[1].replace("10.240.250.255", "10.240.251.255")
    fakes.holds("mangle.PREROUTING", *RULES, none, another)
    assert "older rule" in fakes.run("--check", *GIVEN).line["reason"]
    assert fakes.run(*GIVEN).code == 0
    assert fakes.rules("mangle.PREROUTING") == RULES


@pytest.mark.parametrize("missing", RULES)
def test_the_check_fails_when_any_one_rule_is_missing(fakes, missing):
    fakes.holds("mangle.PREROUTING", *(each for each in RULES if each != missing))
    ran = fakes.run("--check", *GIVEN)
    assert (ran.code, ran.line["reason"]) == (1, "a rule isn't in place")
    assert fakes.changes() == []


@pytest.mark.parametrize("which", range(len(OF_APPS)))
def test_the_check_fails_when_a_rules_exception_is_missing(fakes, which):
    bare = OF_APPS[which].replace(f"{BUT_ITS_OWN} ", "")
    fakes.holds("mangle.PREROUTING", *(bare if each == OF_APPS[which] else each for each in RULES))
    assert fakes.run("--check", *GIVEN).code == 1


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
@pytest.mark.parametrize("which", [0, 1, 2, 3, 4])
def test_a_range_of_another_shape_is_couldnt_check_and_changes_nothing(fakes, given, which):
    ranges = [*GIVEN[:which], given, *GIVEN[which + 1 :]]
    ran = fakes.run(*ranges)
    assert (ran.code, ran.line["answer"]) == (3, "couldn't check")
    assert not (fakes.folder / "calls").exists()


def test_too_few_ranges_are_couldnt_check(fakes):
    assert fakes.run(*GIVEN[:4]).code == 3


@pytest.mark.parametrize("apps", ["10.0.0.0/8", "10.241.0.0/24", "10.239.255.0/24"])
def test_an_apps_subnet_outside_the_reserved_range_is_couldnt_check(fakes, apps):
    ran = fakes.run(RANGE, LAUNCHES, apps, *GIVEN[3:])
    assert (ran.code, "isn't inside" in ran.line["reason"]) == (3, True)
    assert not (fakes.folder / "calls").exists()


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


def test_the_boot_service_has_its_new_ranges_before_the_script_is_replaced(world, monkeypatch):
    """The new script would misread an earlier service's ranges, if the server restarted between."""
    world.run()
    root = world.kit.root
    script = root / "usr/local/lib/sds/firewall.sh"
    service = root / "etc/systemd/system/sds-firewall.service"
    script.write_text("an older one")
    service.write_text("an older one")
    found = []
    reload = world.server.run

    def looked(command, given=None):
        if command == ["systemctl", "daemon-reload"]:
            found.append((script.read_text(), " ".join(GIVEN) in service.read_text()))
        return reload(command, given)

    monkeypatch.setattr(world.server, "run", looked)
    assert world.run()[0] == 0
    assert found == [("an older one", True)]


def test_a_rule_the_server_refuses_stops_the_run_with_its_reason(world):
    world.server.failing.add("firewall")
    code, lines, _ = world.run()
    assert (code, lines[-2]["reason"]) == (1, "iptables refused a rule")
    assert not any(name.startswith("sds-") for name in world.server.networks_)
