"""Placing one secret value in one of the client's containers (D-168), as `landlord_place` states
the ask: the value as a read-only file at `/run/sds/<name>`, readable only by the container
process's user, and never in an image, a build argument, or the process's environment.

The container is the one running container of an app on the asking client's list: Coolify names
an app's container by its uuid and a suffix, and a preview's with `-pr-`, which isn't the app. A
name the landlord never places by this ask (`NEVER_PLACED`) is refused on the landlord's own
knowledge (rules 18, 35), so no ask replaces one. A name placed once (`PLACED_ONCE`, the instance's
Bitwarden token) is placed where no file of its name is: where its file holds the same value it's
placed again without a write, and where it holds another, or the path isn't a file, it's refused or
couldn't check. The value goes only into the file: no answer, reason, or log line holds it (rule
23).

The folder and the file are owned by the container process's user: its uid and gid, as `id` run
in the container gives them (an exec runs as the container's configured user, a name or none
resolved there), set on the archive's entries. A user that can't be resolved is couldn't check,
and nothing is placed. An image with no `id` program to run (a distroless or scratch image) can
never take a placed secret, and asking again can't change that: it's refused, as the contract's
`NO_ID_PROGRAM`, with its own fixed reason (`NO_ID`) logged, not as a failure to resolve; nothing
is placed.
"""

import hmac
import io
import tarfile
from typing import Final

from sds.identity_and_secrets.landlord_place import (
    LONGEST_SECRET_NAME,
    NEVER_PLACED,
    PLACED_ONCE,
    SECRET_NAME,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
)
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY, is_a_value
from sds.identity_and_secrets.placed_file import LARGEST_FILE
from sds.landlord.answers import Answer, refused
from sds.landlord.clients import Client
from sds.landlord.launches import Launches
from sds.landlord.vendors import Docker, PathKind, VendorFailed

PLACED_FOLDER: Final = "/run/sds"
PREVIEW: Final = "-pr-"
# What `id` may take and write when it resolves the process's user.
ID_TIMEOUT: Final = 10.0
ID_CAP: Final = 64
# What an exec exits with when its command isn't in the image (127) or can't be run there (126).
NOT_RUNNABLE: Final = frozenset({126, 127})
NO_ID: Final = (
    "the image has no `id` program to name its process's user, so no secret can be placed in it"
)
# A uid or gid is an unsigned 32-bit number; the largest, (uid_t)-1, means "no change" to chown.
LARGEST_ID: Final = 2**32 - 2


def is_placeable(ask: dict[str, str]) -> bool:
    """Whether the ask's name and value are of the contract's shapes; a reserved name is, and is
    refused when it's acted on."""
    name, value = ask[NAME_KEY], ask[VALUE_KEY]
    return (
        len(name) <= LONGEST_SECRET_NAME
        and SECRET_NAME.fullmatch(name) is not None
        and is_a_value(value)
        and len(value.encode()) <= LARGEST_FILE
    )


def place(launches: Launches, client: Client, ask: dict[str, str]) -> Answer:
    resource, name = ask[RESOURCE], ask[NAME_KEY]
    app = client.apps.get(resource)
    if app is None or name in NEVER_PLACED:
        return refused(resource)
    docker = launches.docker
    container = apps_container(docker, app)
    # One container's places take turns, so a name placed once is checked and written as one.
    with launches.lock(f"place {container}"):
        return _place(docker, container, resource, name, ask[VALUE_KEY])


def apps_container(docker: Docker, app: str) -> str:
    """The name of the one running container of the Coolify application `app`, or `VendorFailed`."""
    found = [each for each in docker.running_named(f"{app}-") if PREVIEW not in each.name]
    if len(found) != 1:
        raise VendorFailed(f"the app has {len(found)} running containers, not one")
    return found[0].name


def _place(docker: Docker, container: str, resource: str, name: str, value: str) -> Answer:
    placed = Answer(200, {RESOURCE: resource, NAME_KEY: name}, resource)
    if name in PLACED_ONCE:
        held = file_in(docker, container, f"{PLACED_FOLDER}/{name}")
        if held is not None:
            same = hmac.compare_digest(held, value.encode())
            return placed if same else refused(resource)
    uid = _process_id(docker, container, "-u")
    gid = None if uid is None else _process_id(docker, container, "-g")
    if uid is None or gid is None:
        return Answer(
            REFUSED_STATUS, {REFUSED_KEY: Refusal.NO_ID_PROGRAM.value}, resource, reason=NO_ID
        )
    archive = _archive(name, value.encode(), (uid, gid))
    docker.put_archive(container, PLACED_FOLDER.rsplit("/", 1)[0], archive, keep_owners=True)
    return placed


def file_in(docker: Docker, container: str, path: str) -> bytes | None:
    """What the file at `path` in the container holds, or None when nothing is there."""
    kind = docker.kind(container, path)
    if kind is None:
        return None
    if kind is not PathKind.FILE:
        raise VendorFailed("the placed path is there and isn't a file")
    with docker.archive(container, path) as stream, tarfile.open(fileobj=stream, mode="r|") as tar:
        for member in tar:
            if member.isfile() and member.size <= LARGEST_FILE:
                read = tar.extractfile(member)
                if read is not None:
                    return read.read()
    raise VendorFailed("the placed file couldn't be read back")


def _process_id(docker: Docker, container: str, which: str) -> int | None:
    """The process user's uid (`-u`) or gid (`-g`), as `id` in the container gives it, or None
    when the image has no `id` to run."""
    executed = docker.execute(container, ("id", which), "/", ID_TIMEOUT, ID_CAP)
    if executed.exit_code in NOT_RUNNABLE:
        return None
    given = executed.output.strip()
    if executed.exit_code != 0 or executed.cut or not given.isdigit() or int(given) > LARGEST_ID:
        raise VendorFailed("the container's process user couldn't be resolved")
    return int(given)


def _archive(name: str, value: bytes, owner: tuple[int, int]) -> bytes:
    archived = io.BytesIO()
    folder = PLACED_FOLDER.rsplit("/", 1)[1]
    with tarfile.open(fileobj=archived, mode="w", format=tarfile.PAX_FORMAT) as tar:
        entry = tarfile.TarInfo(folder)
        entry.type, entry.mode = tarfile.DIRTYPE, 0o700
        entry.uid, entry.gid = owner
        tar.addfile(entry)
        placed = tarfile.TarInfo(f"{folder}/{name}")
        placed.mode, placed.size = 0o400, len(value)
        placed.uid, placed.gid = owner
        tar.addfile(placed, io.BytesIO(value))
    return archived.getvalue()
