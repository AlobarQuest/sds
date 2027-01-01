"""How the landlord builds a member's image: for a migration (`migrations`), and for an app it
builds itself (`app_images`). It's the one build path, so each build has the same limits, network,
and time.

- The commit's files, in the app's folder, are fetched from GitHub by the landlord itself, by the
  commit (D-173), and built from the member's own Dockerfile on the server's Docker, with no build
  argument and no secret (Infra Brain 2).
- Limits: a build takes the landlord's migration limits (`MigrationSettings`), CPU, memory, and a
  time limit, which count against the client's share while it goes on (`claimed`, D-155). One that
  would pass the share, or for a client with no share, is couldn't check. One past its time limit is
  ended by closing its connection to Docker.
- Its network: its `RUN` steps run on a network of the build's own, cut from the launches' range and
  probed as a launch's is (`launch_network`). One that can't be made or proven is couldn't check,
  and nothing is built. It's removed as the build ends, however it ends. One a stopped landlord left
  is removed by the next build of that name, or by the reaper at its time limit.

Each thing removed is named in a log line before it is (rule 25). A remove that fails is logged by
name, and what was asked stands.
"""

import io
import tarfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from sds.landlord.clients import Client
from sds.landlord.created import is_over_share
from sds.landlord.launch_network import open_network, remove_left_probes
from sds.landlord.launches import EXPIRES_LABEL, LABEL, Launches, is_the_landlords
from sds.landlord.logs import log
from sds.landlord.settings import MigrationSettings
from sds.landlord.vendors import Docker, VendorFailed

NO_SHARE: Final = "the client's list gives it no share of the server"
OVER_SHARE: Final = "it would pass the client's share of the server"


@dataclass(frozen=True)
class Build:
    """One build. `whose` says in a log line what it's for; `name` is its network's, which the
    landlord names, with `network_labels`; `image` is what it's tagged as, with `labels`;
    `context` is a tar of its files, and `dockerfile` the Dockerfile's path in it."""

    whose: str
    name: str
    network_labels: Mapping[str, str]
    image: str
    labels: Mapping[str, str]
    context: bytes
    dockerfile: str


@contextmanager
def claimed(
    launches: Launches, name: str, client_name: str, client: Client, limits: MigrationSettings
) -> Iterator[None]:
    """Holds the limits of the client's share, under `name`, while a build or a run goes on, or
    raises `VendorFailed`. The client's lock is held only while the share is looked at."""
    with launches.lock(f"client {client_name}"):
        if client.share is None:
            raise VendorFailed(NO_SHARE)
        if is_over_share(launches, client_name, client, limits.cpu_millicores, limits.memory_mib):
            raise VendorFailed(OVER_SHARE)
        launches.migrating[name] = (client_name, limits.cpu_millicores, limits.memory_mib)
    try:
        yield
    finally:
        launches.migrating.pop(name, None)


def build_image(launches: Launches, limits: MigrationSettings, build: Build) -> None:
    """Builds the image on a proven network of the build's own, which is removed whatever
    happens."""
    docker, name = launches.docker, build.name
    expiry = launches.now() + timedelta(seconds=limits.seconds)
    if _stands(docker, name):
        remove_left_probes(docker, name)
        _remove_network(docker, build, f"what {build.whose} build left part way")
    try:
        labels = {**build.network_labels, EXPIRES_LABEL: expiry.isoformat()}
        unproven = open_network(launches, name, labels)
        if unproven is not None:
            raise VendorFailed(unproven)
        docker.build_image(
            build.image,
            build.context,
            build.dockerfile,
            cpu_millicores=limits.cpu_millicores,
            memory_mib=limits.memory_mib,
            timeout=limits.seconds,
            labels=build.labels,
            network=name,
        )
    finally:
        _remove_network(docker, build, f"{build.whose} build is over")


def _stands(docker: Docker, name: str) -> bool:
    """Whether the build's network `name` stands, the landlord's own by its label and its name."""
    return any(each.name == name and is_the_landlords(each) for each in docker.networks(LABEL))


def _remove_network(docker: Docker, build: Build, why: str) -> None:
    def remove(name: str) -> None:
        # Another's network of the name, which is why ours couldn't be made, is never removed.
        if _stands(docker, name):
            docker.remove_network(name)

    remove_named(remove, f"{build.whose} build network", build.name, why)


def remove_named(remove: Callable[[str], None], what: str, name: str, why: str) -> bool:
    """Removes `name`, named in a log line first; whether it was removed."""
    log(f"removing {what}: {why}", name=name)
    try:
        remove(name)
    except VendorFailed as error:
        # Not swallowed: what was asked stands, and the one left is logged by name with a reason
        # that holds no secret, for the reaper or the Warden to remove.
        log(f"{what} can't be removed", name=name, reason=str(error))
        return False
    return True


def text_in(context: bytes, path: str) -> str | None:
    """The text of the file at `path` in the tar `context`, or None when there's no plain file of
    text there."""
    with tarfile.open(fileobj=io.BytesIO(context)) as tar:
        try:
            file = tar.extractfile(path) if tar.getmember(path).isfile() else None
            return None if file is None else file.read().decode()
        except (KeyError, UnicodeDecodeError):
            # Not swallowed: no such file, or one that isn't text, which None says.
            return None
