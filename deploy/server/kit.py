"""Puts SDS on a server for one named client, from that client's settings file (rule 15): the
firewall's boot service, the client's networks, the landlord, the record's database, the landlord's
list, which names the record so that it can be backed up, the landlord's secrets, the instance,
Change Manager, and the timer of the put-back pass. Run it on the server, as root, from the root of
this repository:

    .venv/bin/python deploy/server/kit.py <settings file>

`docs/operations/server-run.md` says how to make the settings file, what a person does, and how to
undo a run. A second client's instance is made on the same server by a run with that client's own
file. The clients share one landlord, one firewall, and one timer, so a run compares its file with
every other client's first, and changes nothing where they don't fit together (`kit_others`).

Nothing is made until the settings are read whole (rule 20) and the reserved address range is known
to be free. Each step looks before it acts, so running it again goes on from where it stopped, and a
run with nothing left to do changes nothing.

    .venv/bin/python deploy/server/kit.py --check <settings file>

changes nothing. It says how a run names the record on the landlord's list, and checks the reserved
range, whether the client fits beside the server's other clients, whether the firewall lets a
client's containers ask their DNS servers, who is on the client's networks, whether the list names
the record, whether the record can be backed up, whether the landlord's own state is, and the
put-back pass (`put_back.py`): its timer, a pause, and the client's last pass that finished.

Each line it prints is one JSON object (Code Brain 3): one for each step, with its answer and
whether it changed anything, then the run's answer. No line holds a secret. A step that needs a
person says what to do in `person`, and the run stops there. The last one is a bucket for the
client's backups: without it the record can't be backed up, so the run never ends as passed. A run
that's done gives in `person` what a person still has to do: clear the Warden's stop. It exits 0 for
passed, 1 for failed, 3 for couldn't check, and 4 when a person's step is next.
"""

import argparse
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from kit_coolify import KitsCoolify
from kit_derived import DOCKER_SOCKET, read_settings, records_entry
from kit_dns import check_the_dns, dns_check
from kit_instance import change_manager, instance, instances_files, wardens_stop
from kit_landlord import (
    STATES_BACKUP,
    images,
    landlord,
    landlords_files,
    landlords_readiness,
    landlords_secrets,
    place_in_coolify,
    read_the_secrets,
    states_backup_check,
    the_list,
)
from kit_lock import LOCK, Busy, held
from kit_networks import (
    check_the_members,
    check_the_private_address,
    check_the_range,
    check_the_standing_networks,
    firewall,
    members_check,
    networks,
    range_check,
    standing_landlord,
)
from kit_others import clients_check, clients_on_the_server, follow_the_file, keep_the_places
from kit_record import (
    BACKUPS,
    LISTED,
    backups,
    backups_check,
    listed_check,
    migrations,
    record,
    records_database,
)
from kit_run import EXIT_CODES, Kit, StopRun, say
from kit_secrets import read_secrets
from kit_server import Server
from kit_settings import KitSettings
from kit_timer import PASS_LIMIT, put_back_timer, timer_checks

from sds.checks.result import Answer, Result, combine
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.settings import SettingsRefusedError
from sds.landlord.vendors import VendorFailed

A_PERSONS_STEP: Final = 4
# How long a run waits for a put-back pass to end: longer than one may take.
PASS_WAIT: Final = PASS_LIMIT + 60
CHECK: Final = "--check"
THE_LIST: Final = "landlord's list"

# In order: each rests on the ones before it, and none before the range's check makes anything.
STEPS: Final[tuple[tuple[str, Callable[[Kit], bool]], ...]] = (
    ("reserved range", check_the_range),
    ("probe's private address", check_the_private_address),
    ("moved settings file", follow_the_file),
    ("clients on the server", clients_on_the_server),
    ("standing networks", check_the_standing_networks),
    # Before the firewall, whose rules would cut a container off from a private DNS server.
    ("clients' DNS", check_the_dns),
    ("secrets", read_the_secrets),
    ("images", images),
    # Before anything is made for the client, so that every other run knows of it from then on.
    ("settings file's place", keep_the_places),
    ("firewall", firewall),
    ("networks", networks),
    ("place in Coolify", place_in_coolify),
    ("landlord", landlord),
    ("landlord's files", landlords_files),
    ("record's database", records_database),
    # As soon as the uuid is known, so that a record's step that stops the run holds up no change to
    # what the client may reach.
    (THE_LIST, the_list),
    # Only now, so that no landlord holds a secret before its list says whose it is.
    ("landlord's secrets", landlords_secrets),
    ("record", record),
    ("record's migrations", migrations),
    ("instance", instance),
    ("instance's files", instances_files),
    ("Change Manager", change_manager),
    # Before the checks, so that a run one of them stops leaves the timer in place.
    ("put-back timer", put_back_timer),
    ("networks' members", check_the_members),
    ("landlord's readiness", landlords_readiness),
    ("Warden's stop", wardens_stop),
    (BACKUPS, backups),
)
# What `--check` asks of a standing landlord.
CHECKS: Final[tuple[tuple[str, Callable[[Server, KitSettings, str], Result]], ...]] = (
    ("networks' members", members_check),
    (LISTED, listed_check),
    (BACKUPS, backups_check),
    (STATES_BACKUP, states_backup_check),
)


class HeldToken:
    """Coolify's token as its adapter reads it: held for this run, from Bitwarden."""

    def __init__(self, value: SecretValue) -> None:
        self._value = value

    def read(self) -> CredentialAnswer:
        return CredentialAnswer(Read.THE_VALUE, self._value)


def the_servers_kit(settings: KitSettings) -> Kit:
    outbound = Outbound(https_sender(), sleep=time.sleep)
    host = settings.coolify["host"]
    return Kit(
        settings,
        Server(DOCKER_SOCKET),
        coolify_with=lambda token: KitsCoolify(host, HeldToken(token), outbound),
        read_secrets=read_secrets,
    )


def run(kit: Kit) -> int:
    """Each step in order, until one stops the run; the exit code."""
    changed = []
    for name, step in STEPS:
        try:
            if step(kit):
                changed.append(name)
        except StopRun as stop:
            person = "; ".join(each for each in (stop.person, kit.left) if each)
            say(step=name, answer=stop.answer.value, reason=stop.reason, person=person)
            say(run="stopped", at=name, answer=stop.answer.value, changed=changed)
            return A_PERSONS_STEP if stop.person else EXIT_CODES[stop.answer]
        except VendorFailed as error:
            # Not swallowed: the run stops, couldn't check, with the vendor's reason, which holds
            # no secret.
            answer = Answer.COULDNT_CHECK
            say(step=name, answer=answer.value, reason=str(error))
            say(run="stopped", at=name, answer=answer.value, changed=changed)
            return EXIT_CODES[answer]
        say(step=name, answer=Answer.PASSED.value, changed=name in changed)
    say(run="done", answer=Answer.PASSED.value, changed=changed, person=kit.left)
    return EXIT_CODES[Answer.PASSED]


def results_of(kit: Kit) -> list[Result]:
    """Each check's answer. They need no secret and change nothing."""
    results = [
        range_check(kit.server, kit.settings.server["reserved_range"]),
        clients_check(kit),
        dns_check(kit),
    ]
    try:
        found = standing_landlord(kit.server, kit.settings)
    except (StopRun, VendorFailed) as error:
        # Not swallowed: no landlord to check by is couldn't check, with the reason.
        results += [Result(name, Answer.COULDNT_CHECK, str(error)) for name, _ in CHECKS]
    else:
        results += [each(kit.server, kit.settings, found) for _, each in CHECKS]
    return [*results, *timer_checks(kit)]


def check(kit: Kit) -> int:
    """How a run names the record on the landlord's list, and the checks. The uuid is Coolify's to
    give, so only a run knows it."""
    entry = records_entry(kit.settings, "the uuid Coolify gives its database")
    say(plan=THE_LIST, record=entry)
    results = results_of(kit)
    for each in results:
        say(step=each.check, answer=each.answer.value, reason=each.reason)
    whole = combine("the check", results)
    say(run="done", answer=whole.answer.value, changed=[])
    return EXIT_CODES[whole.answer]


def main(
    argv: Sequence[str],
    kit_for: Callable[[KitSettings], Kit] = the_servers_kit,
    user: Callable[[], int] = os.geteuid,
    lock: Path = LOCK,
    wait: float = PASS_WAIT,
) -> int:
    parser = argparse.ArgumentParser(prog="kit.py", description="Put SDS on this server.")
    parser.add_argument(CHECK, action="store_true", help="change nothing, and check")
    parser.add_argument("settings", type=Path, help="the client's settings file")
    given = parser.parse_args(argv)
    act = check if given.check else run
    return on_the_server(given.settings, act, kit_for, user, lock, wait)


def on_the_server(
    settings_file: Path,
    act: Callable[[Kit], int],
    kit_for: Callable[[KitSettings], Kit],
    user: Callable[[], int],
    lock: Path,
    wait: float,
) -> int:
    """What `act` gives on the server's kit, as root, with the settings read whole, while no other
    run or put-back pass goes on; or the refusal's exit code."""
    if user() != 0:
        return _refused(Answer.COULDNT_CHECK, "run it as root")
    try:
        # Held for the whole run, so two never act at once, whatever file each is given.
        with held(lock, wait):
            try:
                settings = read_settings(settings_file)
            except SettingsRefusedError as refusal:
                reason = "the settings are refused"
                return _refused(Answer.FAILED, reason, problems=refusal.problems)
            return act(kit_for(settings))
    except Busy:
        # Not swallowed: the other run goes on, and this one says so.
        return _refused(Answer.COULDNT_CHECK, "another run is going")


def _refused(answer: Answer, reason: str, problems: Sequence[str] = ()) -> int:
    say(run="refused", answer=answer.value, reason=reason, problems=list(problems))
    return EXIT_CODES[answer]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
