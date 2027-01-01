"""The server's side of the kit: the reserved range, the firewall's rules that a boot service keeps,
the client's three networks, and who is on them (D-155, D-161, rules 19 and 26).

- The apps' network and the instance's have the shared proxy on them, at its fixed address on
  each (`sds.landlord.proxy_networks`), which the landlord holds from then on. The third is the
  client's own landlord network, with no way out: the landlord joins every client's, and an
  instance joins its own client's alone, so no network holds two clients' instances.
- A network in place in another subnet, or with a way out it shouldn't have, is failed and left as
  it is, for a person to decide about: an address outside the reserved range escapes the firewall.
"""

from collections.abc import Collection, Sequence
from ipaddress import IPv4Network, ip_network
from pathlib import Path
from typing import Final

from kit_derived import Names
from kit_run import Kit, StopRun, couldnt_check, failed
from kit_server import Network, Server
from kit_settings import INSTANCE, LANDLORD, KitSettings

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result
from sds.landlord.launch_network import LINK_LOCAL, PRIVATE
from sds.landlord.launches import LABEL as LAUNCH
from sds.landlord.network_labels import CLIENT_LABEL, LANDLORDS, PURPOSE_LABEL
from sds.landlord.proxy_networks import hold, others_range
from sds.landlord.vendors import VendorFailed

HERE: Final = Path(__file__).parent
APPS: Final = "apps"
# What Docker names a network's bridge on the server, before the start of the network's id.
BRIDGE: Final = "br-"
ID_SHOWN: Final = 12
ROUTE_KINDS: Final = frozenset({"unreachable", "blackhole", "prohibit", "throw"})
SCRIPT: Final = "firewall.sh"
SCRIPTS_FOLDER: Final = "usr/local/lib/sds"
BOOT_SERVICE: Final = "sds-firewall.service"
SERVICES_FOLDER: Final = "etc/systemd/system"
# systemd's name for a service file's first section.
FIRST_SECTION: Final = "[Unit]"
FIREWALL_ANSWERS: Final = {0: Answer.PASSED, 1: Answer.FAILED}


def range_check(server: Server, reserved: IPv4Network) -> Result:
    """Whether nothing but SDS uses the reserved range: no other Docker network's subnet and no
    route of the server's overlaps it. SDS's own networks are known by the labels it gives them."""
    check = "reserved range"
    try:
        networks = server.every_network()
        ours = [each for each in networks if {PURPOSE_LABEL, LAUNCH} & set(each.labels)]
        others = [each for each in networks if each not in ours]
        taken = [
            f"the Docker network {each.name}"
            for each in others
            if any(ip_network(subnet, strict=False).overlaps(reserved) for subnet in _ipv4(each))
        ]
        listed = server.run(["ip", "-4", "route", "show", "table", "all"])
        if listed.code != 0:
            return Result(check, Answer.COULDNT_CHECK, "the server's routes couldn't be read")
        bridges = {f"{BRIDGE}{each.id[:ID_SHOWN]}" for each in ours}
        taken += _routes_in(listed.output, reserved, bridges)
    except (VendorFailed, ValueError) as error:
        # Not swallowed: what can't be read is couldn't check, and the run stops on it.
        return Result(check, Answer.COULDNT_CHECK, f"it couldn't be read: {_named(error)}")
    if taken:
        return Result(check, Answer.FAILED, f"it's taken by {', '.join(sorted(set(taken)))}")
    return Result(check, Answer.PASSED)


def _named(error: Exception) -> str:
    return str(error) if isinstance(error, VendorFailed) else type(error).__name__


def _ipv4(network: Network) -> list[str]:
    return [subnet for subnet in network.subnets if ":" not in subnet]


def _routes_in(listed: str, reserved: IPv4Network, bridges: set[str]) -> list[str]:
    """Each route `ip` lists that overlaps `reserved`, but one through a bridge of SDS's own."""
    found = []
    for line in listed.splitlines():
        words = line.split()
        if words and (words[0] in ROUTE_KINDS or words[0] in {"local", "broadcast", "multicast"}):
            words = words[1:]
        # A route by several ways lists each on a `nexthop` line, under the line with its range.
        if not words or words[0] in {"default", "nexthop"}:
            continue
        device = words[words.index("dev") + 1] if "dev" in words[:-1] else ""
        if ip_network(words[0], strict=False).overlaps(reserved) and device not in bridges:
            found.append(f"a route through {device or 'no device'}")
    return found


def check_the_range(kit: Kit) -> bool:
    _go_on(range_check(kit.server, kit.settings.server["reserved_range"]))
    return False


def check_the_private_address(kit: Kit) -> bool:
    """The probe's private address isn't one of the server's own: the first rule refuses those, so
    the probe would pass with the second rule missing."""
    listed = kit.server.run(["ip", "-4", "route", "show", "table", "local"])
    if listed.code != 0:
        raise couldnt_check("the server's own addresses couldn't be read")
    lines = [line.split() for line in listed.output.splitlines()]
    if ["local", str(kit.settings.server["private_address"])] in [words[:2] for words in lines]:
        raise failed("server.private_address is one of the server's own addresses")
    return False


def _go_on(result: Result) -> None:
    if result.answer is not Answer.PASSED:
        raise StopRun(result.answer, result.reason)


def boot_service(ranges: Sequence[str]) -> str:
    """The firewall's boot service, which puts the rules in place at every boot (D-161, D-164).
    Tried again until it works. Docker starts all the same: other work on the server runs on it, and
    the landlord's probe refuses every launch until the script has put in the rule the probe tries,
    which for a link-local address is the last."""
    return f"""{FIRST_SECTION}
Description=Refuse client networks the addresses that SDS's firewall rules name
Wants=network-pre.target
After=network-pre.target ufw.service netfilter-persistent.service
Before=docker.service
StartLimitIntervalSec=0

[Service]
Type=oneshot
RemainAfterExit=yes
Restart=on-failure
RestartSec=10
ExecStart=/bin/bash /{SCRIPTS_FOLDER}/{SCRIPT} {" ".join(ranges)}

[Install]
WantedBy=multi-user.target
"""


def check_the_standing_networks(kit: Kit) -> bool:
    """Every network of SDS's on the server is inside its own range, a launch's inside the
    launches' and any other inside the reserved one, checked before the firewall's boot service is
    given the two: one outside would lose its rules."""
    server = kit.settings.server
    for each in kit.server.every_network():
        ours = {PURPOSE_LABEL, LAUNCH} & set(each.labels)
        inside = server["launch_subnet" if LAUNCH in each.labels else "reserved_range"]
        if ours and not all(ip_network(s).subnet_of(inside) for s in _ipv4(each)):
            raise failed(f"{each.name} is outside {inside}, its range; it's left as it is")
    return False


def firewall(kit: Kit) -> bool:
    """The rules, and the boot service that puts them back after a restart of the server. The script
    runs here first, for its reason when it can't; the boot service then runs it again, which
    changes nothing, and is active from then on. The service is written before the script: an older
    script takes these ranges as more to refuse a launch, and a restart between the two is safe."""
    server = kit.settings.server
    first, *more = _apps_subnets(kit)
    ours = (server["reserved_range"], server["launch_subnet"], first)
    ranges = [str(each) for each in (*ours, LINK_LOCAL, *PRIVATE, *more)]
    script = kit.root / SCRIPTS_FOLDER / SCRIPT
    changed = write_if_other(kit.root / SERVICES_FOLDER / BOOT_SERVICE, boot_service(ranges))
    if changed:
        systemctl(kit, "daemon-reload")
    if write_if_other(script, (HERE / SCRIPT).read_text()):
        changed = True
    if kit.server.run(["systemctl", "is-enabled", "--quiet", BOOT_SERVICE]).code != 0:
        changed = True
        systemctl(kit, "enable", BOOT_SERVICE)
    ran = kit.server.run(["bash", str(script), *ranges])
    said = object_from((ran.output.splitlines() or [""])[-1]) or {}
    answer = FIREWALL_ANSWERS.get(ran.code, Answer.COULDNT_CHECK)
    if answer is not Answer.PASSED:
        raise StopRun(answer, str(said.get("reason") or "the firewall's script gave no answer"))
    if changed or kit.server.run(["systemctl", "is-active", "--quiet", BOOT_SERVICE]).code != 0:
        changed = True
        systemctl(kit, "restart", BOOT_SERVICE)
    return changed or said.get("changed") is not False


def _apps_subnets(kit: Kit) -> list[IPv4Network]:
    """The apps' subnet of every client on the server, by its settings file and by its network that
    stands, in one order whichever client the run is for."""
    given = {each.server["apps_subnet"] for each in (kit.settings, *kit.others)}
    networks = [n for n in kit.server.every_network() if n.labels.get(PURPOSE_LABEL) == APPS]
    return sorted(given | {IPv4Network(subnet) for each in networks for subnet in _ipv4(each)})


def systemctl(kit: Kit, *arguments: str) -> None:
    if kit.server.run(["systemctl", *arguments]).code != 0:
        raise failed(f"systemctl {arguments[0]} failed")


def write_if_other(path: Path, text: str) -> bool:
    """Writes `text` at `path` unless it's there already; whether it did."""
    try:
        if path.is_file() and path.read_text() == text:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o644)
    except (OSError, UnicodeDecodeError) as error:
        raise failed(f"{path} couldn't be written: {type(error).__name__}") from None
    return True


def networks(kit: Kit) -> bool:
    server, names = kit.settings.server, kit.names
    wanted = (
        (names.apps_network, APPS, server["apps_subnet"]),
        (names.instance_network, "instance", server["instance_subnet"]),
        (names.landlord_network, LANDLORDS, server["landlord_subnet"]),
    )
    standing = {each.name: each for each in kit.server.every_network()}
    changed = False
    for name, purpose, subnet in wanted:
        internal = purpose == LANDLORDS
        others = None if internal else str(others_range(subnet))
        found = standing.get(name)
        if found is None:
            labels = {CLIENT_LABEL: names.client, PURPOSE_LABEL: purpose}
            kit.server.make_network(name, str(subnet), labels, internal=internal, others=others)
            changed = True
        elif (found.subnets, found.ranges, found.internal) != (
            (str(subnet),),
            () if others is None else (others,),
            internal,
        ):
            raise failed(f"{name} is in place in another shape; it's left as it is")
        if not internal and hold(kit.server, server["proxy"], name):
            changed = True
    return changed


def join(server: Server, container: str, network: str) -> bool:
    """Puts the container on the network unless it's on it, running or not; whether it did."""
    found = server.details(container)
    if found is not None and network in found.networks:
        return False
    server.connect(container, network)
    return True


def check_not_anothers(
    kit: Kit, on: Collection[str], what: str, *, is_the_landlord: bool = False
) -> None:
    """Stops when `on`, the networks `what` is on, has another client's among them. The landlord is
    on each client's landlord network, and on no other of a client's."""
    for network in kit.server.every_network():
        whose = network.labels.get(CLIENT_LABEL)
        if is_the_landlord and network.labels.get(PURPOSE_LABEL) == LANDLORDS:
            continue
        if network.name in on and whose not in (None, kit.settings.name):
            raise failed(f"{what} is on another client's network; it's left as it is")


def standing_landlord(server: Server, settings: KitSettings) -> str:
    """The one landlord's container on the server, by its name and its pinned image."""
    found = [
        name
        for name in server.named("landlord-")
        if (each := server.details(name)) and each.image == settings.images[LANDLORD]
    ]
    if len(found) != 1:
        raise couldnt_check(f"{len(found)} landlords run the pinned image, not one")
    return found[0]


def members_check(server: Server, settings: KitSettings, landlord: str) -> Result:
    """Whether the client's landlord network holds the landlord and that client's instance and
    nothing else, and the instance is on its own two networks alone. Until both have joined, it's
    couldn't check."""
    check, names = "networks' members", Names(settings.name)
    wanted = {landlord: settings.images[LANDLORD], names.instance: settings.images[INSTANCE]}
    try:
        on = server.members(names.landlord_network)
        if on - set(wanted) == {settings.server["proxy"]}:
            reason = (
                f"{names.landlord_network} holds the proxy, which Coolify joins to it when it starts"
                " the proxy, and the landlord takes off: wait a minute, and run this again"
            )
            return Result(check, Answer.FAILED, reason)
        if on - set(wanted):
            return Result(check, Answer.FAILED, f"{names.landlord_network} holds another container")
        if set(wanted) - on:
            missing = ", ".join(sorted(set(wanted) - on))
            reason = f"{missing} hasn't joined {names.landlord_network}"
            return Result(check, Answer.COULDNT_CHECK, reason)
        found = {name: server.details(name) for name in wanted}
    except VendorFailed as error:
        # Not swallowed: what can't be read is couldn't check, with the reason.
        return Result(check, Answer.COULDNT_CHECK, str(error))
    if any(each is None or each.image != wanted[name] for name, each in found.items()):
        return Result(check, Answer.FAILED, "one of the two doesn't run its pinned image")
    instance = found[names.instance]
    if instance and instance.networks != {names.instance_network, names.landlord_network}:
        return Result(check, Answer.FAILED, f"{names.instance} is on another network too")
    return Result(check, Answer.PASSED)


def check_the_members(kit: Kit) -> bool:
    _go_on(members_check(kit.server, kit.settings, kit.landlord))
    return False
