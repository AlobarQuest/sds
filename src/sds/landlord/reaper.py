"""The time limit (D-163): every launch past its expiry is removed, found by the landlord's own
labels, so a launch an instance left behind, or one started before the landlord restarted, never
runs on. A probe left behind, a launch's network left without its container, and a migration's run
the landlord left, by a restart, with its image, go the same way. Each removal is named in the log
before it's done (rule 25).

The reaper acts only on what is the landlord's own by its label and its name both: a launch, or
its network, named as `launch_name` names one, a probe named as `launch_network` names one, or a
migration's run named as `run_name` names one, and that run's image, tagged with its commit. Any
other, even one with the label, is never touched. One of its own whose expiry can't be
read couldn't check: it's left, and logged, never taken as expired.

`reap`, and the image pass for a migration's image left with no run (`left_images`), run once at
start, and then every `REAP_EVERY_S` seconds on a thread of its own; a pass that fails is logged,
and the next pass tries again (rule 21).
"""

import threading
from datetime import datetime
from typing import Final

from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.landlord.journal import JournalError
from sds.landlord.launch_network import CONTROL_PREFIX, PROBE_PREFIX
from sds.landlord.launches import (
    COMMIT_LABEL,
    KIND_LAUNCH,
    KIND_MIGRATION,
    KIND_PROBE,
    LABEL,
    Launches,
    expiry_of,
    is_a_launch_name,
    remove_launch,
)
from sds.landlord.left_images import reap_left_images
from sds.landlord.logs import log
from sds.landlord.migrations import is_a_run_name, remove_run, run_image
from sds.landlord.vendors import Container, VendorFailed

REAP_EVERY_S: Final = 30.0
PAST_ITS_TIME_LIMIT: Final = "past its time limit"


def reap(launches: Launches) -> list[str]:
    """Removes each launch, probe, and launch's network past its expiry; the names removed."""
    now, docker = launches.now(), launches.docker
    removed = []
    for container in docker.containers(LABEL):
        if not _is_its_own(container) or not _is_past(container, now):
            continue
        kind = container.labels.get(LABEL)
        commit = container.labels.get(COMMIT_LABEL)
        if kind == KIND_LAUNCH:
            with launches.lock(container.name):
                remove_launch(launches, container, PAST_ITS_TIME_LIMIT)
        elif kind == KIND_MIGRATION and is_a_commit(commit):
            assert commit is not None
            image = run_image(container.name, commit)
            remove_run(launches, container.name, image, PAST_ITS_TIME_LIMIT)
        else:
            log(f"removing: {PAST_ITS_TIME_LIMIT}", name=container.name)
            docker.remove_container(container.name)
        removed.append(container.name)
    standing = {container.name for container in docker.containers(LABEL)}
    for network in docker.networks(LABEL):
        if (
            network.labels.get(LABEL) == KIND_LAUNCH
            and is_a_launch_name(network.name)
            and network.name not in standing
            and _is_past(network, now)
        ):
            log(f"removing: {PAST_ITS_TIME_LIMIT}", name=network.name)
            docker.remove_network(network.name)
            removed.append(network.name)
    return removed


def _is_its_own(container: Container) -> bool:
    """Whether the container is a launch or a probe the landlord named, by its label and name."""
    kind, name = container.labels.get(LABEL), container.name
    if kind == KIND_LAUNCH:
        return is_a_launch_name(name)
    if kind == KIND_MIGRATION:
        return is_a_run_name(name)
    if kind == KIND_PROBE:
        return any(
            name.startswith(prefix) and is_a_launch_name(name.removeprefix(prefix))
            for prefix in (PROBE_PREFIX, CONTROL_PREFIX)
        )
    return False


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
            except (VendorFailed, JournalError) as error:
                # Not swallowed: logged, and the next pass tries again.
                log("a pass of the reaper failed", reason=str(error))
            except Exception as error:
                # Not swallowed: logged by its type alone, since its text can quote Docker's reply,
                # and the next pass tries again, so no error ends the time limit.
                log("a pass of the reaper failed", error=type(error).__name__)
        if stop.wait(REAP_EVERY_S):
            return
