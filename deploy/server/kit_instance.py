"""The client's instance and its Change Manager. Coolify makes a new container at each deploy, with
none of the files placed in the last and on its destination's network alone; so after every deploy
this step places them again and joins the instance to the client's landlord network.

A new container gets the Warden's stop as the server keeps it (`kit_stop`), which holds until a
person clears it (rule 35). It gets the heartbeat's address when the settings give its Bitwarden ID;
without one a person places it. The landlord credential is the landlord's to make, and it keeps only
a hash: a new container gets the same one back when the settings give the ID of a secret that
holds it, and otherwise the kit has the landlord make another.

Change Manager is the landlord's to create, on the instance's own ask, as onboarding asks it.
"""

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from kit_derived import (
    ENVIRONMENT,
    HASHES_FILE,
    change_managers_host,
    change_managers_settings,
    instances_settings,
)
from kit_landlord import place
from kit_networks import HERE, join, write_if_other
from kit_record import SETTINGS_FILE, clients_folder, new_resource
from kit_run import (
    PYTHON,
    Kit,
    check_runs_as_given,
    couldnt_check,
    failed,
)
from kit_secrets import (
    INSTANCES_CREDENTIAL,
    INSTANCES_HEARTBEAT,
    INSTANCES_TOKEN,
    is_given,
)
from kit_server import Details
from kit_settings import CHANGE_MANAGER, INSTANCE
from kit_stop import StopSwitch
from kit_timer import PAUSED, is_paused

from sds.change_manager.places import CREDENTIAL_FILE
from sds.change_manager.run import PORT as CHANGE_MANAGERS_PORT
from sds.checks.json_object import object_from
from sds.identity_and_secrets.private_hosts import Private
from sds.instance.places import (
    HEARTBEAT_ADDRESS_FILE,
    LANDLORD_CREDENTIAL_FILE,
    WARDENS_STOP_FILE,
)
from sds.instance.wardens_stop import is_clear
from sds.landlord.client_names import host_entries
from sds.landlord.place_secret import PREVIEW
from sds.landlord.vendors import HostEntry, VendorFailed

SETTINGS_MODE: Final = 0o444
ROOT: Final = (0, 0)
ASK: Final = "ask_change_manager.py"
ASK_REFUSED: Final = 2
# How a person clears the stop, as root on the server. `docs/operations/server-run.md` gives it too.
CLEAR_THE_STOP: Final = ".venv/bin/python deploy/server/wardens_stop.py clear {client}"
NO_HEARTBEAT: Final = (
    "the instance sends no heartbeat until a person places its address:"
    " `docs/operations/server-run.md`, under The instance's health and heartbeat, says how"
)
STORED_IS_OLD: Final = (
    "`secrets.landlord_credential` holds another credential than the instance's, so a pass can't"
    " put it back: `docs/operations/server-run.md`, under The instance's landlord credential, says"
    " more"
)


def instance(kit: Kit) -> bool:
    """The instance's container, deployed with the host entries it needs now."""
    names, settings, coolify = kit.names, kit.settings, kit.coolify
    called = (
        change_managers_host(settings),
        *settings.client["app_hosts"],
        *settings.server["served_here"],
    )
    hosts = host_entries(kit.server, tuple(dict.fromkeys(called)), names.instance_network)

    def on_these_hosts() -> bool | None:
        # Running or not: a new one can't start until its files are placed.
        return True if _is_on(kit.server.details(names.instance), hosts) else None

    app = coolify.app_named(kit.project, ENVIRONMENT, names.instance)
    standing = kit.server.details(names.instance)
    if standing is not None:
        check_runs_as_given(standing, settings.images[INSTANCE], settings.limits[INSTANCE])
    changed = False
    if app is None:
        app = coolify.create_private_app(
            new_resource(kit, names.instance, INSTANCE),
            settings.images[INSTANCE],
            Private.INSTANCE.port,
            names.instance,
            hosts,
        )
        changed = True
    elif standing is not None and on_these_hosts() is None:
        # The settings give it other names, or its network another subnet.
        coolify.set_hosts(app, hosts)
        changed = True
    if changed or standing is None:
        coolify.start_app(app)
        kit.until("the instance's container", on_these_hosts)
        changed = True
        # Checked again before any secret is placed in it: Coolify may hold another image.
        deployed = kit.server.details(names.instance)
        if deployed is None:
            raise couldnt_check("the instance's new container is gone")
        check_runs_as_given(deployed, settings.images[INSTANCE], settings.limits[INSTANCE])
    return changed


def _is_on(found: Details | None, hosts: Sequence[HostEntry]) -> bool:
    """Whether the container is there with these host entries and no other."""
    wanted = {f"{each.name}:{each.address}" for each in hosts}
    # Docker gives an entry with a colon or an equals sign, by its version.
    return found is not None and {each.replace("=", ":", 1) for each in found.hosts} == wanted


def wardens_stop(kit: Kit) -> bool:
    """Says what a person has to do when the instance's Warden's stop still holds (rule 35), which
    the kit never clears, when its heartbeat has no address, when the settings' landlord credential
    isn't the instance's, and when the put-back pass is paused."""
    if is_paused(kit.root):
        kit.also_left(PAUSED)
    if _stored_is_old(kit):
        kit.also_left(STORED_IS_OLD)
    if kit.server.kind(kit.names.instance, str(HEARTBEAT_ADDRESS_FILE)) is None:
        kit.also_left(NO_HEARTBEAT)
    held = kit.server.read_file(kit.names.instance, str(WARDENS_STOP_FILE))
    if held is None or not is_clear(held):
        # Last, so the line ends with the command alone.
        kit.also_left(
            "the Warden's stop is set, so the instance acts on nothing until a person clears it: "
            + CLEAR_THE_STOP.format(client=kit.settings.name)
        )
    return False


def stop_switch(kit: Kit, container: str = "") -> StopSwitch:
    """The client's switch, for the instance's container by its name, or by the ID given."""
    return StopSwitch(kit.server, container or kit.names.instance, clients_folder(kit))


def _stored_is_old(kit: Kit) -> bool:
    """Whether the settings give a landlord credential that isn't the one the instance holds."""
    if not is_given(kit.settings, INSTANCES_CREDENTIAL):
        return False
    held = kit.server.read_file(kit.names.instance, str(LANDLORD_CREDENTIAL_FILE))
    return held != INSTANCES_CREDENTIAL.text(kit.secrets).encode()


def instances_files(kit: Kit) -> bool:
    """What the instance starts on, its landlord network, and its answer that it's ready."""
    container = kit.names.instance
    due = restart_due(kit, INSTANCE)
    text = instances_settings(kit.settings, kit.landlord, kit.record)
    # The stop first, so the instance never runs a pass without it.
    changed = stop_switch(kit).settle()
    # It reads these two at its start, and each of the others when it uses it.
    placed = place_settings(kit, container, text)
    placed = (
        place(kit, container, INSTANCES_TOKEN.file, INSTANCES_TOKEN.text(kit.secrets)) or placed
    )
    changed = _credential(kit) or changed
    if is_given(kit.settings, INSTANCES_HEARTBEAT):
        address = INSTANCES_HEARTBEAT.text(kit.secrets)
        changed = place(kit, container, INSTANCES_HEARTBEAT.file, address) or changed
    placed = _restart(kit, container, INSTANCE, placed or due)
    kit.until(f"{container}, running", lambda: kit.runs(container))
    changed = join(kit.server, container, kit.names.landlord_network) or changed
    for which in ("live", "ready"):
        kit.answers(container, f"http://127.0.0.1:{Private.INSTANCE.port}/health/{which}")
    return changed or placed


def place_settings(kit: Kit, container: str, text: str) -> bool:
    if kit.server.read_file(container, SETTINGS_FILE) == text.encode():
        return False
    folder, _, name = SETTINGS_FILE.rpartition("/")
    kit.server.write_file(container, folder, name, text.encode(), SETTINGS_MODE, ROOT)
    return True


def restart_mark(kit: Kit, part: str) -> Path:
    return clients_folder(kit) / f"{part}.restart-due"


def restart_due(kit: Kit, part: str) -> bool:
    """Whether a run stopped between placing the part's files and restarting it. Marks this one as
    begun, so that the next would know."""
    return not write_if_other(restart_mark(kit, part), "")


def _restart(kit: Kit, container: str, part: str, due: bool) -> bool:
    """Restarts the container when that's due, or when it isn't running; whether it did. Docker
    keeps its files and networks; Coolify would make a new one with neither."""
    restarts = due or kit.runs(container) is None
    if restarts:
        kit.server.restart(container)
    restart_mark(kit, part).unlink()
    return restarts


def _credential(kit: Kit) -> bool:
    """The instance's landlord credential, unless the one placed is the one the landlord knows
    (D-126): Bitwarden's, when that's the one, or else a new one, made by the landlord's own
    command. A new one passes from file to file, and only a person stores it."""
    server, client, landlord = kit.server, kit.settings.name, kit.landlord
    path = str(LANDLORD_CREDENTIAL_FILE)
    made = kit.names.new_credential
    remove = ("rm", "-f", "--", made)
    if server.read_file(landlord, made) is not None:
        # One left by a run that stopped here: the command never writes over a file.
        kit.execute(landlord, remove, "removing a credential left over")
    held = server.read_file(kit.names.instance, path)
    if held is not None and landlord_knows(kit, held):
        return False
    if is_given(kit.settings, INSTANCES_CREDENTIAL):
        stored = INSTANCES_CREDENTIAL.text(kit.secrets).encode()
        if landlord_knows(kit, stored):
            server.place_file(kit.names.instance, INSTANCES_CREDENTIAL.file, stored)
            return True
    issue = (PYTHON, "-m", "sds.landlord.issue_credential")
    given = ("--hashes", HASHES_FILE, "--client", client, "--to", made)
    kit.execute(landlord, (*issue, *given), "making the landlord credential")
    credential = server.read_file(landlord, made)
    if credential is None:
        raise VendorFailed("the landlord credential isn't where it was made")
    server.place_file(kit.names.instance, INSTANCES_CREDENTIAL.file, credential)
    kit.execute(landlord, remove, "removing the landlord credential's first copy")
    return True


def landlord_knows(kit: Kit, credential: bytes) -> bool:
    """Whether the landlord keeps this credential's hash for the client."""
    hashes = object_from(kit.server.read_file(kit.landlord, HASHES_FILE) or b"{}")
    if hashes is None:
        raise couldnt_check("the landlord's hashes can't be read")
    return hashlib.sha256(credential).hexdigest() == hashes.get(kit.settings.name)


def change_manager(kit: Kit) -> bool:
    """The client's Change Manager, asked of the landlord by the instance (rule 18), on its settings
    and its credential. Asking again answers the one that's there, which is deployed again when the
    settings give it other public names to call."""
    names, coolify, settings = kit.names, kit.coolify, kit.settings
    hosts = host_entries(kit.server, settings.server["served_here"], names.instance_network)
    before = coolify.app_named(kit.project, ENVIRONMENT, names.change_manager)
    _ask_for_change_manager(kit)
    app = coolify.app_named(kit.project, ENVIRONMENT, names.change_manager)
    if app is None:
        raise couldnt_check("Coolify doesn't list the Change Manager the landlord created")
    if before is not None and not _containers_of(kit, app):
        coolify.start_app(app)
    [container] = kit.until(
        "Change Manager's one container", lambda: _one(_containers_of(kit, app))
    )
    moved = not _is_on(kit.server.details(container), hosts)
    if moved:
        coolify.set_hosts(app, hosts)
        coolify.start_app(app)

        def on_these_hosts() -> list[str] | None:
            standing = _containers_of(kit, app)
            return _one([each for each in standing if _is_on(kit.server.details(each), hosts)])

        [container] = kit.until("Change Manager on its host entries", on_these_hosts)
    found = kit.until("Change Manager's container", lambda: kit.server.details(container))
    check_runs_as_given(found, settings.images[CHANGE_MANAGER], settings.limits[CHANGE_MANAGER])
    due = restart_due(kit, CHANGE_MANAGER)
    placed = place_settings(kit, container, change_managers_settings(settings))
    credential = kit.secrets["change_manager_credential"].reveal()
    placed = place(kit, container, CREDENTIAL_FILE.name, credential) or placed
    placed = _restart(kit, container, CHANGE_MANAGER, placed or due)
    kit.answers(container, f"http://127.0.0.1:{CHANGE_MANAGERS_PORT}/health/live")
    return placed or moved or before is None


def _containers_of(kit: Kit, app: str) -> list[str]:
    return [name for name in kit.server.named(f"{app}-") if PREVIEW not in name]


def _one(found: list[str]) -> list[str] | None:
    return found if len(found) == 1 else None


def _ask_for_change_manager(kit: Kit) -> None:
    limits = kit.settings.limits[CHANGE_MANAGER]
    command = [
        *("docker", "exec", "-i", kit.names.instance, PYTHON, "-"),
        *("--settings", SETTINGS_FILE, "--network", kit.names.instance_network),
        *("--port", str(CHANGE_MANAGERS_PORT)),
        *("--cpu-millicores", str(limits.cpu_millicores)),
        *("--memory-mib", str(limits.memory_mib)),
    ]
    ran = kit.server.run(command, (HERE / ASK).read_text())
    if ran.code != 0:
        said = object_from((ran.output.splitlines() or [""])[-1]) or {}
        answer = failed if ran.code == ASK_REFUSED else couldnt_check
        raise answer(f"the ask for Change Manager: {said.get('reason') or f'it exited {ran.code}'}")
