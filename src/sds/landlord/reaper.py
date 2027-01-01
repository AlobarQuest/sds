"""The time limit (D-163): every launch past its expiry is removed, found by the landlord's own
labels, so a launch an instance left behind, or one started before the landlord restarted, never
runs on. A probe left behind, a launch's network left without its container, and a migration's run
the landlord left, by a restart, with its image, and a build's network, go the same way. Each
removal is named in the log before it's done (rule 25).

A pass goes on past what it can't finish: a container or network it can't remove, and a launch whose
lock an ask holds. Each is logged by its name, and the next pass tries it again, so one client's
launch never holds up another's time limit. A launch whose record is damaged is removed as any other
is: the record isn't what says whose it is or when it expires.

The reaper acts only on what is the landlord's own by its label and its name both
(`is_the_landlords`): a launch, or its network, named as `launch_name` names one, a probe named as
`launch_network` names one, a migration's run, or its build's network, named as `run_name` names
one, that run's image, tagged with its commit, the network of a build of an app's image
(`app_sources`), or a backup's proof that a killed command left (`backup_proof`). The network of a
build still going in this landlord (`Launches.migrating`) is left, whatever its expiry says. Any
other, even one with the label, is never touched, and such a container is logged. One of its own
whose expiry can't be read couldn't check: it's left, and logged, never taken as expired.

`reap`, the image pass for a migration's image left with no run (`left_images`), and the one for an
app's older images (`app_images`) run once at start, and then every `REAP_EVERY_S` seconds on a
thread of its own; a pass that fails is logged, and the next pass tries again (rule 21).
"""

import threading
from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import Final

from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.landlord.app_images import reap_app_images
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    KIND_APP_BUILD,
    KIND_LAUNCH,
    KIND_MIGRATION,
    LABEL,
    LOCK_TAKEN,
    Launches,
    expiry_of,
    is_the_landlords,
    remove_launch,
)
from sds.landlord.left_images import reap_left_images
from sds.landlord.logs import log
from sds.landlord.migrations import remove_run, run_image
from sds.landlord.schedule import every, why
from sds.landlord.vendors import Container, Hosting

REAP_EVERY_S: Final = 30.0
PAST_ITS_TIME_LIMIT: Final = "past its time limit"
NOT_REMOVED: Final = "it can't be removed, so it's left for the next pass"


def reap(launches: Launches) -> list[str]:
    """Removes each launch, migration's run, probe, backup's proof, and network of the first two
    past its expiry; the names removed."""
    now, docker = launches.now(), launches.docker
    removed = [
        container.name
        for container in docker.containers(LABEL)
        if _is_its_own(container)
        and _is_past(container, now)
        and _is_removed(container.name, lambda each=container: _remove(launches, each))
    ]
    standing = {container.name for container in docker.containers(LABEL)}
    for network in docker.networks(LABEL):
        if (
            is_the_landlords(network)
            and network.name not in standing
            and _is_past(network, now)
            and _is_removed(network.name, lambda each=network: _remove_network(launches, each))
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
        log(NOT_REMOVED, name=name, **why(error))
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


def _remove_network(launches: Launches, network: Container) -> bool:
    """Removes the network; False when it's a build's and still in use, or its client's lock is
    taken. That lock is the one a build takes while it claims its name in `migrating`, so a build
    can't claim this name between the check and the remove."""
    if network.labels.get(LABEL) not in (KIND_MIGRATION, KIND_APP_BUILD):
        return _remove_the_network(launches, network.name)
    with launches.lock_if_free(f"client {network.labels.get(CLIENT_LABEL)}") as held:
        if not held:
            log(LOCK_TAKEN, name=network.name)
            return False
        if network.name in launches.migrating:
            return False
        return _remove_the_network(launches, network.name)


def _remove_the_network(launches: Launches, name: str) -> bool:
    log(f"removing: {PAST_ITS_TIME_LIMIT}", name=name)
    launches.docker.remove_network(name)
    return True


def _is_its_own(container: Container) -> bool:
    """Whether the landlord made the container; one that's only labelled so is logged, and left."""
    if is_the_landlords(container):
        return True
    log("it's labelled as the landlord's and isn't named so, so it's left", name=container.name)
    return False


def _is_past(container: Container, now: datetime) -> bool:
    """Whether the container or network is past its expiry; one whose expiry can't be read is
    logged and taken as not past, so it's left."""
    expiry = expiry_of(container)
    if expiry is None:
        log("its time limit can't be read, so it's left", name=container.name)
        return False
    return expiry <= now


def reap_every(
    launches: Launches,
    hosting: Hosting,
    stop: threading.Event,
    finished: Callable[[], object] = lambda: None,
) -> None:
    """Reaps, and removes the images migrations left (`left_images`) and each app's older images
    (`app_images`), until `stop` is set. `finished` is called after each time all three finish."""
    passes = (
        partial(reap, launches),
        partial(reap_left_images, launches),
        partial(reap_app_images, launches, hosting),
    )
    every(REAP_EVERY_S, stop, "a pass of the reaper failed", *passes, finished=finished)
