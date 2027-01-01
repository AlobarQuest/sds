"""Where an app that already runs stands, as a takeover's move, its put-back, and a deploy of an
image the landlord built (`app_images`) look at it: which of its containers run, whether one is well
on the network it should be on, and which commit it runs.

Coolify names an image it builds for the full commit it was built from, as the landlord does, so
the tag of the image that a container runs says its commit. A tag that isn't a full commit id says
nothing.
"""

import re
from typing import Final, Protocol

from sds.landlord.coolify_labels import APP_LABEL
from sds.landlord.created import APP
from sds.landlord.docker_moving import HEALTHY, MovingDocker
from sds.landlord.hold_moves import is_a_preview, is_held_as
from sds.landlord.moves import Move, Resource, is_a_sha256
from sds.landlord.vendors import Container, VendorFailed

BUILT_FROM: Final = re.compile(r"[^@\s]+:([0-9a-f]{40})")


class ListsContainers(Protocol):
    def containers(self, label: str) -> list[Container]:
        """Each container with the label, running or not, or `VendorFailed`."""
        ...


def commit_in(image: str) -> str | None:
    """The commit that `image`, as a container names it, was built from, if its tag says one."""
    found = BUILT_FROM.fullmatch(image)
    return None if found is None else found[1]


def containers_of(docker: ListsContainers, app: str) -> list[Container]:
    """Each of the app's containers, running or not, but a preview's. `VendorFailed` for one that
    can't be told by an id."""
    it = Resource(APP, app, "")
    found = [e for e in docker.containers(f"{APP_LABEL}={app}") if not is_a_preview(e, it)]
    if not all(is_a_sha256(each.id) for each in found):
        raise VendorFailed("Docker gives no id for one of the app's containers")
    return found


def new_ones(docker: MovingDocker, move: Move) -> list[Container]:
    """The app's running containers that aren't from before the move."""
    return [
        each
        for each in containers_of(docker, move.app)
        if each.running and each.id not in move.old_containers
    ]


def runs_another_commit(docker: MovingDocker, move: Move) -> bool:
    """Whether a running container of the app's is of another commit than the move's, or doesn't say
    which: someone else deployed it."""
    running = [docker.stood(e.id) for e in containers_of(docker, move.app) if e.running]
    commits = {commit_in(each.container.image) for each in running if each is not None}
    return bool(commits - {move.record["commit"]})


def why_not_standing(docker: MovingDocker, move: Move, network: str) -> str | None:
    """Why the app doesn't stand on `network` alone, well, and as its one running container; None
    when it does. `runs_another_commit` says whether it's at the move's commit."""
    running = [each for each in containers_of(docker, move.app) if each.running]
    if len(running) != 1:
        return f"the app has {len(running)} running containers, and should have one"
    [container] = running
    if not is_held_as(container, Resource(APP, move.app, network)):
        return "the app's container isn't named as the hosting names one"
    if set(container.networks) != {network}:
        return f"the app's container isn't on {network} alone"
    stood = docker.stood(container.id)
    if stood is None:
        return "the app's container has gone"
    if stood.health != HEALTHY:
        return "the app's container isn't healthy"
    return None
