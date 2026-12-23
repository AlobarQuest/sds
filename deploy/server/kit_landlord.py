"""The kit's steps for the landlord: the images, the client's place in Coolify, the landlord itself,
a Coolify service made from `landlord.compose.yaml` that holds the hosting credential (rule 18), and
its list, once the record that the list names is made. The landlord joins the client's landlord
network after each start, since Coolify makes its container on the service's own network alone. Its
secrets come last, once its list says whose it is, and then its buckets file, so that no bucket is
there without its credential.

And a check of the backup of the landlord's own state, which changes nothing: a person makes its
bucket (`docs/operations/landlord-backups.md`)."""

import tomllib
from typing import Final

from kit_backups import buckets_file
from kit_derived import (
    BUCKETS_SETTING,
    CLIENTS_FILE,
    DOCKER_SOCKET,
    ENVIRONMENT,
    LANDLORD_NAME,
    LAUNCHES_FOLDER,
    STATE,
    landlords_environment,
    landlords_list,
)
from kit_networks import HERE, check_not_anothers, join
from kit_run import (
    EXEC_CAP,
    EXEC_LIMIT,
    PYTHON,
    Kit,
    a_persons_step,
    check_runs_as_given,
    couldnt_check,
    failed,
)
from kit_secrets import landlords, secret_homes
from kit_server import Details, Server
from kit_settings import LANDLORD, KitSettings

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result
from sds.identity_and_secrets.private_hosts import Private
from sds.instance.places import PLACED
from sds.landlord.client_list import KEPT
from sds.landlord.clients import ListError, Share
from sds.landlord.coolify import DIGEST
from sds.landlord.readiness import NO_BACKUP, STATE_BACKUP
from sds.landlord.vendors import VendorFailed

COMPOSE: Final = "landlord.compose.yaml"
# What its compose file mounts: a volume for each folder it writes to, and Docker's socket.
MOUNTS: Final = frozenset(
    {("volume", STATE), ("volume", str(PLACED)), (DOCKER_SOCKET, DOCKER_SOCKET)}
)
# The network of the destination every Coolify server starts with, where the service's record goes.
COOLIFYS_NETWORK: Final = "coolify"
STATE_MODE: Final = 0o600
CHANGE_LIST: Final = "sds.landlord.change_list"
STATES_BACKUP: Final = "landlord's state's backup"
# Prints what the landlord's health gives under one name. It's a 503, with the same body, while any
# check hasn't passed.
HEALTHS_ANSWER: Final = """
import json, sys, urllib.error, urllib.request
try:
    reply = urllib.request.urlopen(sys.argv[1], timeout=10)
except urllib.error.HTTPError as error:
    reply = error
print(json.load(reply)[sys.argv[2]])
"""


def nobody_elses(kit: Kit) -> bool:
    """No landlord on the server serves another client: this one's settings and range would replace
    that client's. Checked before anything is changed."""
    for container in kit.server.named("landlord-"):
        check_nobody_elses(kit, container)
    return False


def read_the_secrets(kit: Kit) -> bool:
    kit.secrets = kit.read_secrets(kit.settings, secret_homes(kit.settings))
    return False


def images(kit: Kit) -> bool:
    """Each pinned image is on the server, pulled when it isn't."""
    changed = False
    for name, image in kit.settings.images.items():
        if kit.server.run(["docker", "image", "inspect", image]).code == 0:
            continue
        if kit.server.run(["docker", "pull", "--quiet", image]).code != 0:
            raise a_persons_step(
                f"the {name} image couldn't be pulled",
                "check its digest, and log root's Docker in to its registry if it's private",
            )
        changed = True
    return changed


def place_in_coolify(kit: Kit) -> bool:
    """The client's project, and the destinations of its two networks, which a person adds:
    Coolify's API makes a destination only with a new network of its own, outside the reserved
    range."""
    kit.project, changed = kit.coolify.project(kit.names.project)
    kit.destinations = kit.coolify.destinations(kit.settings.coolify["server"])
    wanted = (kit.names.apps_network, kit.names.instance_network)
    missing = [each for each in wanted if each not in kit.destinations]
    if missing:
        raise a_persons_step(
            f"Coolify has no destination for {' or '.join(missing)}",
            "in Coolify's UI, add a destination on the server for each, and set its network to"
            " that name, which is there already",
        )
    if COOLIFYS_NETWORK not in kit.destinations:
        raise couldnt_check(f"Coolify has no destination for its own network, {COOLIFYS_NETWORK}")
    return changed


def landlord(kit: Kit) -> bool:
    """The landlord's service, running on the settings the file gives."""
    coolify, server, settings = kit.coolify, kit.server, kit.settings
    limits, image = settings.limits[LANDLORD], settings.images[LANDLORD]
    environment = landlords_environment(settings)
    image_name, image_sha256 = image.split(DIGEST)
    variables = environment | {
        "SDS_LANDLORD_IMAGE_NAME": image_name,
        "SDS_LANDLORD_IMAGE_SHA256": image_sha256,
        "SDS_LANDLORD_CPUS": f"{limits.cpu_millicores / 1000:g}",
        "SDS_LANDLORD_MEMORY": f"{limits.memory_mib}m",
        "SDS_DOCKER_SOCKET_GID": str(_sockets_group(kit)),
    }
    project, changed = coolify.project(LANDLORD_NAME)
    service = coolify.service_named(project, ENVIRONMENT, LANDLORD_NAME)
    if service is None:
        service = coolify.create_service(
            LANDLORD_NAME,
            project,
            ENVIRONMENT,
            settings.coolify["server"],
            kit.destinations[COOLIFYS_NETWORK],
            (HERE / COMPOSE).read_text(),
        )
        changed = True
    kit.landlord = f"landlord-{service}"

    def on_these_settings() -> bool | None:
        found = kit.runs(kit.landlord)
        given = {} if found is None else found.environment
        same = all(given.get(name, "") == value for name, value in environment.items())
        return True if found is not None and same else None

    standing = server.details(kit.landlord)
    if standing is not None:
        check_the_landlord(standing, image, limits)
    if on_these_settings() is None:
        changed = True
        coolify.set_service_variables(service, variables)
        if standing is not None and standing.running:
            coolify.stop_service(service)
            kit.until("the landlord's stop", lambda: None if kit.runs(kit.landlord) else True)
        coolify.start_service(service)
        kit.until("the landlord on its settings", on_these_settings)
        started = server.details(kit.landlord)
        if started is not None:
            check_the_landlord(started, image, limits)
    return changed


def check_the_landlord(found: Details, image: str, limits: Share) -> None:
    """Stops, too, when the landlord's container has more access than its compose file gives it, by
    an earlier kit's file or by Coolify: before its secrets are placed there."""
    check_runs_as_given(found, image, limits)
    if not found.least_access or found.mounts != MOUNTS:
        raise failed(f"{found.name} has more access than {COMPOSE} gives; it's left as it is")


def _sockets_group(kit: Kit) -> int:
    try:
        return (kit.root / DOCKER_SOCKET.lstrip("/")).stat().st_gid
    except OSError as error:
        raise couldnt_check(
            f"Docker's socket's group couldn't be read: {type(error).__name__}"
        ) from None


def landlords_files(kit: Kit) -> bool:
    """The landlord's place on the client's landlord network, which says whose it is until its list
    does, and its launches' folder; then it answers. A landlord with no container until this run may
    have another client's list on its volume, so that's looked at again first."""
    server, container = kit.server, kit.landlord
    check_nobody_elses(kit, container)
    changed = join(server, container, kit.names.landlord_network)
    if server.kind(container, LAUNCHES_FOLDER) is None:
        kit.execute(container, ("mkdir", "-m", "0700", LAUNCHES_FOLDER), "the launches' folder")
        changed = True
    kit.answers(container, f"http://127.0.0.1:{Private.LANDLORD.port}/health")
    return changed


def the_list(kit: Kit) -> bool:
    """The landlord's list, which it reads at each ask. It names the record by its database's uuid
    in Coolify, so it's written after that's made and only then, and never without the record."""
    listed = landlords_list(kit.settings, kit.project, kit.destinations, kit.record)
    if kit.server.read_file(kit.landlord, CLIENTS_FILE) == listed.encode():
        return False
    check_nobody_elses(kit, kit.landlord)
    _change_list(kit, listed)
    return True


def landlords_secrets(kit: Kit) -> bool:
    """The landlord's secrets, placed only once its list is in place, and its buckets file. It reads
    each when it uses it, so none needs a restart."""
    changed = False
    for each in landlords(kit.settings):
        changed = place(kit, kit.landlord, each.file, each.text(kit.secrets)) or changed
    return _place_the_buckets(kit) or changed


def _place_the_buckets(kit: Kit) -> bool:
    """The landlord's buckets file, with the places the settings give; another client's stays."""
    if not kit.settings.backups:
        return False
    path = kit.settings.landlord[BUCKETS_SETTING]
    held = kit.server.read_file(kit.landlord, path)
    try:
        text = buckets_file(held, kit.settings.backups, kit.settings.name)
    except (ValueError, ListError) as error:
        why = str(error) if isinstance(error, ListError) else type(error).__name__
        raise failed(f"the landlord's buckets file can't be changed: {why}") from None
    if text is None:
        return False
    folder, _, name = path.rpartition("/")
    owner = kit.server.owner(kit.landlord, folder)
    kit.server.write_file(kit.landlord, folder, name, text.encode(), STATE_MODE, owner)
    return True


def _change_list(kit: Kit, listed: str) -> None:
    """Puts `listed` in place by the landlord's own command, which checks it whole first."""
    ran = kit.server.run(["docker", "exec", "-i", kit.landlord, PYTHON, "-m", CHANGE_LIST], listed)
    if ran.code != 0:
        said = object_from((ran.output.splitlines() or [""])[-1]) or {}
        problems = said.get("problems")
        named = isinstance(problems, list) and "; ".join(map(str, problems))
        why = named or f"it exited {ran.code}"
        answer = failed if said.get("answer") == Answer.FAILED.value else couldnt_check
        raise answer(f"the landlord's list wasn't changed: {why}")


def landlords_readiness(kit: Kit) -> bool:
    """Waits until every check of the landlord's health has passed (`sds.landlord.readiness`). Its
    own probe is one: it refuses every launch until that shows the firewall's rules in place."""
    kit.answers(kit.landlord, f"http://127.0.0.1:{Private.LANDLORD.port}/health/ready")
    return False


def healths_answer(server: Server, landlord: str, name: str) -> str:
    """What the landlord's health gives under `name`, or nothing when it doesn't say."""
    address = f"http://127.0.0.1:{Private.LANDLORD.port}/health/ready"
    asked = (PYTHON, "-c", HEALTHS_ANSWER, address, name)
    ran = server.execute(landlord, asked, "/", EXEC_LIMIT, EXEC_CAP)
    return ran.output.decode(errors="replace").strip() if ran.exit_code == 0 else ""


def states_backup_check(server: Server, _: KitSettings, landlord: str) -> Result:
    """Whether the landlord has a good copy of its own state, recent enough, by its own health."""
    try:
        said = healths_answer(server, landlord, STATE_BACKUP)
    except VendorFailed as error:
        # Not swallowed: what can't be asked is couldn't check, with the reason.
        return Result(STATES_BACKUP, Answer.COULDNT_CHECK, str(error))
    if said == Answer.PASSED.value:
        return Result(STATES_BACKUP, Answer.PASSED)
    if said == NO_BACKUP:
        reason = (
            "the landlord's state has no backup: `docs/operations/landlord-backups.md`, under"
            " Steps for the landlord's own state, says how to set one up"
        )
        return Result(STATES_BACKUP, Answer.FAILED, reason)
    if said == Answer.FAILED.value:
        reason = f"the landlord's state has no recent copy: `docker logs {landlord}` says why"
        return Result(STATES_BACKUP, Answer.FAILED, reason)
    reason = "the landlord doesn't say whether its state is backed up"
    return Result(STATES_BACKUP, Answer.COULDNT_CHECK, reason)


def check_nobody_elses(kit: Kit, container: str) -> None:
    """Stops when a landlord is another client's: it's on that client's network, which it joins
    before it has a list; or its list, the one in place or the last good one it still uses while
    that is bad, holds that client, which writing it would drop."""
    found = kit.server.inspect(container)
    check_not_anothers(kit, () if found is None else found.networks, "the landlord")
    for path in (CLIENTS_FILE, f"{LAUNCHES_FOLDER}/{KEPT}"):
        held = kit.server.read_file(container, path)
        try:
            clients = tomllib.loads((held or b"").decode()).get("clients", {})
        except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
            raise failed(f"the landlord's list can't be read: {type(error).__name__}") from None
        if set(clients) - {kit.settings.name}:
            raise failed("the landlord's list holds another client; it's left as it is")


def place(kit: Kit, container: str, name: str, value: str) -> bool:
    """Places a file under `/run/sds` for the container's own user alone, unless one is there;
    whether it did. One that's there may be newer than the store's, so it's never replaced."""
    if kit.server.read_file(container, f"{PLACED}/{name}") is not None:
        return False
    kit.server.place_file(container, name, value.encode())
    return True
