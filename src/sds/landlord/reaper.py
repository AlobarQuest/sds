"""The time limit (D-163): every launch past its expiry is removed, found by the landlord's own
labels, so a launch an instance left behind, or one started before the landlord restarted, never
runs on. A probe left behind, and a launch's network left without its container, go the same way.
Each removal is named in the log before it's done (rule 25).

`reap` runs once at start, and then every `REAP_EVERY_S` seconds on a thread of its own; a pass
that fails is logged, and the next pass tries again (rule 21).
"""

import threading
from typing import Final

from sds.landlord.journal import JournalError
from sds.landlord.launches import KIND_LAUNCH, LABEL, Launches, is_expired, remove_launch
from sds.landlord.logs import log
from sds.landlord.vendors import VendorFailed

REAP_EVERY_S: Final = 30.0


def reap(launches: Launches) -> list[str]:
    """Removes each launch, probe, and launch's network past its expiry; the names removed."""
    now, docker = launches.now(), launches.docker
    removed = []
    for container in docker.containers(LABEL):
        if not is_expired(container, now):
            continue
        log("removing past its time limit", name=container.name)
        if container.labels.get(LABEL) == KIND_LAUNCH:
            with launches.lock(container.name):
                remove_launch(launches, container)
        else:
            docker.remove_container(container.name)
        removed.append(container.name)
    standing = {container.name for container in docker.containers(LABEL)}
    for network in docker.networks(LABEL):
        if network.name not in standing and is_expired(network, now):
            log("removing past its time limit", name=network.name)
            docker.remove_network(network.name)
            removed.append(network.name)
    return removed


def reap_every(launches: Launches, stop: threading.Event) -> None:
    """Reaps until `stop` is set."""
    while True:
        try:
            reap(launches)
        except (VendorFailed, JournalError) as error:
            # Not swallowed: logged, and the next pass tries again.
            log("a pass of the reaper failed", reason=str(error))
        except Exception as error:
            # Not swallowed: logged by its type alone, since its text can quote Docker's reply, and
            # the next pass tries again, so no error ends the time limit.
            log("a pass of the reaper failed", error=type(error).__name__)
        if stop.wait(REAP_EVERY_S):
            return
