"""Has the shared proxy read Docker again. The proxy finds an app's address when a container starts
or stops, and not when one changes networks, so after an app's container is moved to its client's
network (`hold_moves`) a throwaway one is started, which exits at once.

It's a probe by its label and its name, on no network, from the probe's pinned image (rule 33), so
the reaper removes it once it's past its time limit, as the last release's does.
"""

import secrets
from datetime import timedelta
from typing import Final

from sds.landlord.docker_proof import NO_NETWORK
from sds.landlord.launch_network import PROBE_CPU_MILLICORES, PROBE_MEMORY_MIB
from sds.landlord.launches import EXPIRES_LABEL, KIND_PROBE, LABEL, PROBE_PREFIX, Launches
from sds.landlord.logs import log
from sds.landlord.vendors import NewContainer, VendorFailed

EXITS: Final = ("python3", "-c", "pass")
LEFT_FOR: Final = timedelta(seconds=60)


def wake_proxy(launches: Launches) -> None:
    docker, image = launches.docker, launches.settings.probe_image
    # Named as the reaper knows a probe: for a launch, by a fingerprint no launch gets.
    name = f"{PROBE_PREFIX}launch-{secrets.token_hex(16)}"
    expiry = launches.now() + LEFT_FOR
    new = NewContainer(
        image=image,
        command=EXITS,
        labels={LABEL: KIND_PROBE, EXPIRES_LABEL: expiry.isoformat()},
        network=NO_NETWORK,
        cpu_millicores=PROBE_CPU_MILLICORES,
        memory_mib=PROBE_MEMORY_MIB,
        folder="/",
    )
    try:
        docker.ensure_image(image)
        docker.create_container(name, new)
        docker.start(name)
    except VendorFailed as error:
        # Without its name, which is new each time, so that one failure is said once.
        raise VendorFailed(str(error).replace(name, "<its container>")) from None
    log("the proxy reads Docker again", name=name)
