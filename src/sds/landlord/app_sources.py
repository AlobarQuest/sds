"""The apps whose images the landlord builds itself, and where each is built from: the repository
and branch, the folder, and the Dockerfile, which the hosting doesn't know for an app that only runs
an image. Every app the create ask makes is one (`create_asks`), and so is one that the landlord
moved to its own build (`move_build`). Any other, made before that or listed by hand, is built by
Coolify, which says itself what it's built from.

The journal keeps each app's source in a record of its own, `{"repository", "branch", "folder",
"dockerfile", "image"}`, beside the created resource's record, whose keys the last release takes as
an exact set. An app is the landlord's to build when it has both, so a source left alone says
nothing. A record that's damaged is `JournalError`, couldn't check, never an app Coolify builds.

`image` is the name of the app's images, made up at its create, or as its move begins. Every
client's images are on the one Docker, where a member's Dockerfile can start from any image it can
name, so this name is random and can't be worked out from the client's name and the app's (rule 18).
"""

import hashlib
import json
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from sds.identity_and_secrets.landlord_create_app import is_a_branch
from sds.identity_and_secrets.landlord_launch_read import is_a_writers_path
from sds.landlord.clients import REPOSITORY_NAME, Client
from sds.landlord.created import APP, KIND, UUID, read_records
from sds.landlord.journal import CLIENT, Journal, JournalError
from sds.landlord.logs import log
from sds.landlord.vendors import AppBranch, AppSource

# Where the create ask's app is built from: it names neither.
ROOT: Final = ""
DOCKERFILE: Final = "Dockerfile"
# No registry answers for a name under `.invalid`, so an image that isn't here is never pulled.
IMAGES_HOST: Final = "images.invalid"
IMAGE_NAME: Final = re.compile(rf"{re.escape(IMAGES_HOST)}/app-[0-9a-f]{{32}}")
SOURCE_KEYS: Final = frozenset({"repository", "branch", "folder", "dockerfile", "image"})


@dataclass(frozen=True)
class OwnApp:
    """An app the landlord builds: its client, the landlord's name for it, its uuid at the hosting,
    where it's built from, and the name of its images, each tagged with its commit."""

    client: str
    resource: str
    uuid: str
    source: AppSource
    image_name: str

    @property
    def build(self) -> str:
        """The name of its builds, and of their network."""
        named = json.dumps([self.client, self.resource]).encode()
        return f"app-build-{hashlib.sha256(named).hexdigest()[:32]}"

    def image(self, commit: str) -> str:
        return f"{self.image_name}:{commit}"


def new_image_name() -> str:
    """A name made up for one app's images."""
    return f"{IMAGES_HOST}/app-{secrets.token_hex(16)}"


def source_record(source: AppSource, image: str) -> dict[str, Any]:
    """The record of an app built from `source`, its images named `image`."""
    return {
        "repository": source.deployed_from.repository,
        "branch": source.deployed_from.branch,
        "folder": source.folder,
        "dockerfile": source.dockerfile,
        "image": image,
    }


def own_from(client: str, resource: str, uuid: str, given: Mapping[str, Any]) -> OwnApp:
    """The app that the source record `given`, one that `is_a_source`, is of."""
    deployed_from = AppBranch(given["repository"], given["branch"])
    source = AppSource(deployed_from, given["folder"], given["dockerfile"])
    return OwnApp(client, resource, uuid, source, given["image"])


def own_app(journal: Journal, client: str, resource: str) -> OwnApp | None:
    """`client`'s app `resource`, when the landlord builds it; None for one the hosting builds."""
    record = read_records(journal).for_client(client).get(resource)
    if record is None or record[CLIENT] != client:
        return None
    return _own(journal, resource, record)


def own_apps(journal: Journal) -> list[OwnApp]:
    """Each app the landlord builds. One whose record is damaged is logged and left out."""
    found = []
    for resource, record in read_records(journal).whole.items():
        try:
            own = _own(journal, resource, record)
        except JournalError as error:
            # Not swallowed: logged by name, and the others are still given.
            log("an app's source can't be read", name=resource, reason=str(error))
            continue
        if own is not None:
            found.append(own)
    return found


def built_by_coolify(listed: Mapping[str, Client], journal: Journal) -> int:
    """How many of the `listed` clients' apps Coolify still builds: each created one with no source
    here, and each listed by hand, a Change Manager too, since the list doesn't say which is one."""
    records = read_records(journal).for_everyone()
    by_hand = [name for each in listed.values() for name in each.apps if name not in records]
    created = [
        name
        for name, record in records.items()
        if record[CLIENT] in listed
        and record[KIND] == APP
        and _kept(journal, record[CLIENT], name) is None
    ]
    return len(by_hand) + len(created)


def _own(journal: Journal, resource: str, record: Mapping[str, Any]) -> OwnApp | None:
    if record[KIND] != APP or record[UUID] is None:
        return None
    given = _kept(journal, record[CLIENT], resource)
    return None if given is None else own_from(record[CLIENT], resource, record[UUID], given)


def _kept(journal: Journal, client: str, resource: str) -> Mapping[str, Any] | None:
    """The record of where the app is built from, or None when there's none."""
    file = journal.app_source(client, resource)
    if file is None:
        return None
    given = file.record
    if given is None or not is_a_source(given):
        raise JournalError(f"the record of where {resource} is built from is damaged")
    return given


def is_a_source(given: Mapping[str, Any]) -> bool:
    """Whether `given` is a whole record of where an app is built from."""
    if given.keys() != SOURCE_KEYS or not all(type(each) is str for each in given.values()):
        return False
    return (
        REPOSITORY_NAME.fullmatch(given["repository"]) is not None
        and is_a_branch(given["branch"])
        and (given["folder"] == ROOT or is_a_writers_path(given["folder"]))
        and is_a_writers_path(given["dockerfile"])
        and IMAGE_NAME.fullmatch(given["image"]) is not None
    )
