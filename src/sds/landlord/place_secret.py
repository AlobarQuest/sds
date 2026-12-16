"""Placing one secret value in one of the client's containers (D-168), as `landlord_place` states
the ask: the value as a read-only file at `/run/sds/<name>`, readable only by the container
process's user, and never in an image, a build argument, or the process's environment.

The container is the one running container of an app on the asking client's list: Coolify names
an app's container by its uuid and a suffix, and a preview's with `-pr-`, which isn't the app. A
name the instance places for itself when the landlord creates it (`RESERVED_NAMES`) is refused on
the landlord's own knowledge (rules 18, 35), so no ask replaces one. The value goes only into the
file: no answer, reason, or log line holds it (rule 23).
"""

import io
import tarfile
from typing import Final

from sds.identity_and_secrets.landlord_place import LONGEST_SECRET_NAME, RESERVED_NAMES, SECRET_NAME
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY, is_a_value
from sds.identity_and_secrets.placed_file import LARGEST_FILE
from sds.landlord.answers import Answer, refused
from sds.landlord.clients import Client
from sds.landlord.vendors import Docker, VendorFailed

PLACED_FOLDER: Final = "/run/sds"
PREVIEW: Final = "-pr-"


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


def place(docker: Docker, client: Client, ask: dict[str, str]) -> Answer:
    resource, name = ask[RESOURCE], ask[NAME_KEY]
    app = client.apps.get(resource)
    if app is None or name in RESERVED_NAMES:
        return refused(resource)
    found = [each for each in docker.running_named(f"{app}-") if PREVIEW not in each.name]
    if len(found) != 1:
        raise VendorFailed(f"the app has {len(found)} running containers, not one")
    docker.put_archive(found[0].name, "/", _archive(name, ask[VALUE_KEY].encode()))
    return Answer(200, {RESOURCE: resource, NAME_KEY: name}, resource)


def _archive(name: str, value: bytes) -> bytes:
    archived = io.BytesIO()
    folder = PLACED_FOLDER.lstrip("/")
    with tarfile.open(fileobj=archived, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for part in ("run", folder):
            entry = tarfile.TarInfo(part)
            entry.type, entry.mode = tarfile.DIRTYPE, 0o755 if part == "run" else 0o700
            tar.addfile(entry)
        placed = tarfile.TarInfo(f"{folder}/{name}")
        placed.mode, placed.size = 0o400, len(value)
        tar.addfile(placed, io.BytesIO(value))
    return archived.getvalue()
