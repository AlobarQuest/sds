"""The time limit (D-163): every launch past its expiry is removed, found by the landlord's own
labels, so a launch an instance left behind, or one started before the landlord restarted, never
runs on. A probe left behind, a launch's network left without its container, and a migration's run
the landlord left, by a restart, with its image, go the same way. Each removal is named in the log
before it's done (rule 25).

A pass goes on past what it can't finish: a container or network it can't remove, a launch whose
record can't be read, and a launch whose lock an ask holds. Each is logged by its name, and the next
pass tries it again, so one client's launch never holds up another's time limit.

The reaper acts only on what is the landlord's own by its label and its name both
(`is_the_landlords`): a launch, or its network, named as `launch_name` names one, a probe named as
`launch_network` names one, or a migration's run named as `run_name` names one, and that run's
image, tagged with its commit. Any other, even one with the label, is never touched. One of its own
whose expiry can't be read couldn't check: it's left, and logged, never taken as expired.

`reap`, and the image pass for a migration's image left with no run (`left_images`), run once at
start, and then every `REAP_EVERY_S` seconds on a thread of its own; a pass that fails is logged,
and the next pass tries again (rule 21).
"""

import threading
from collections.abc import Callable
from datetime import datetime
from typing import Final

from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.landlord.journal import JournalError
from sds.landlord.launches import (
    COMMIT_LABEL,
    KIND_LAUNCH,
    KIND_MIGRATION,
    LABEL,
    LOCK_TAKEN,
    Launches,
    expiry_of,
    is_a_launch_name,
    is_the_landlords,
    remove_launch,
)
from sds.landlord.left_images import reap_left_images
from sds.landlord.logs import log
from sds.landlord.migrations import remove_run, run_image
from sds.landlord.vendors import Container, VendorFailed

REAP_EVERY_S: Final = 30.0
PAST_ITS_TIME_LIMIT: Final = "past its time limit"
NOT_REMOVED: Final = "it can't be removed, so it's left for the next pass"


def reap(launches: Launches) -> list[str]:
    """Removes each launch, probe, and launch's network past its expiry; the names removed."""
    now, docker = launches.now(), launches.docker
    removed = [
        container.name
        for container in docker.containers(LABEL)
        if is_the_landlords(container)
        and _is_past(container, now)
        and _is_removed(container.name, lambda each=container: _remove(launches, each))
    ]
    standing = {container.name for container in docker.containers(LABEL)}
    for network in docker.networks(LABEL):
        if (
            network.labels.get(LABEL) == KIND_LAUNCH
            and is_a_launch_name(network.name)
            and network.name not in standing
            and _is_past(network, now)
            and _is_removed(network.name, lambda name=network.name: _remove_network(launches, name))
        ):
            removed.append(network.name)
    return removed


def _is_removed(name: str, remove: Callable[[], bool]) -> bool:
    """What `remove` gives, whether it removed `name`; False, logged, when it fails."""
    try:
        return remove()
    except Exception as error:
        # Not swallowed: logged by name, the pass goes on to the next, and the next pass tries
        # this one again.
        log(NOT_REMOVED, name=name, **_why(error))
        return False


def _remove(launches: Launches, container: Container) -> bool:
    """Removes the container, with what goes with its kind; False when it's a launch whose lock is
    taken."""
    kind, commit = container.labels.get(LABEL), container.labels.get(COMMIT_LABEL)
    if kind == KIND_LAUNCH:
        with launches.lock_if_free(container.name) as held:
            if held:
                remove_launch(launches, container, PAST_ITS_TIME_LIMIT)
            else:
                log(LOCK_TAKEN, name=container.name)
            return held
    if kind == KIND_MIGRATION and commit is not None and is_a_commit(commit):
        image = run_image(container.name, commit)
        remove_run(launches, container.name, image, PAST_ITS_TIME_LIMIT)
    else:
        log(f"removing: {PAST_ITS_TIME_LIMIT}", name=container.name)
        launches.docker.remove_container(container.name)
    return True


def _remove_network(launches: Launches, name: str) -> bool:
    log(f"removing: {PAST_ITS_TIME_LIMIT}", name=name)
    launches.docker.remove_network(name)
    return True


def _why(error: Exception) -> dict[str, str]:
    """What a log line says of `error`: the reason of one of the landlord's own, which holds no
    secret, and the type alone of any other, since its text can quote Docker's reply."""
    if isinstance(error, VendorFailed | JournalError):
        return {"reason": str(error)}
    return {"error": type(error).__name__}


def _is_past(container: Container, now: datetime) -> bool:
    """Whether the container or network is past its expiry; one whose expiry can't be read is
    logged and taken as not past, so it's left."""
    expiry = expiry_of(container)
    if expiry is None:
        log("its time limit can't be read, so it's left", name=container.name)
        return False
    return expiry <= now


def reap_every(launches: Launches, stop: threading.Event) -> None:
    """Reaps, and removes the images migrations left (`left_images`), until `stop` is set."""
    while True:
        for each_pass in (reap, reap_left_images):
            try:
                each_pass(launches)
            except Exception as error:
                # Not swallowed: logged, and the next pass tries again, so no error ends the time
                # limit.
                log("a pass of the reaper failed", **_why(error))
        if stop.wait(REAP_EVERY_S):
            return
