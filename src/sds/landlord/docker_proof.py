"""What a backup's proof needs of Docker (`backup_proof`), beside a restore's calls: which image a
database's container runs, pinned by its digest, and a throwaway container from it."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Protocol
from urllib.parse import quote, urlencode

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.landlord.docker import MIB, MOST_PROCESSES, NANO_PER_MILLICORE
from sds.landlord.docker_input import DockerWithInput
from sds.landlord.live_databases import InspectingDocker
from sds.landlord.vendors import Container, VendorFailed

IMAGE_ID: Final = re.compile(r"sha256:[0-9a-f]{64}")
# Docker's network that reaches nothing but the container itself.
NO_NETWORK: Final = "none"


@dataclass(frozen=True)
class NewProof:
    """What a throwaway container is created with: a pinned image, run as the image itself says, its
    environment, which holds no secret, its labels, and its limits."""

    image: str
    environment: Mapping[str, str]
    labels: Mapping[str, str]
    cpu_millicores: int
    memory_mib: int


class ProofDocker(InspectingDocker, Protocol):
    """Each method raises `VendorFailed` when Docker fails or answers outside what it states."""

    def pinned_image(self, name: str) -> str:
        """The image the container `name` runs, by its digest, or `VendorFailed` when Docker knows
        none for it."""
        ...

    def create_proof(self, name: str, new: NewProof) -> None:
        """Creates a container on no network, whose output Docker keeps none of."""
        ...

    def start(self, name: str) -> None: ...

    def containers(self, label: str) -> list[Container]:
        """Each container, running or not, that has the label `label`, a name or `name=value`."""
        ...

    def remove_container(self, name: str) -> None:
        """Removes the container and its volumes; one that isn't there is already removed."""
        ...


class ProvingDocker(DockerWithInput):
    def pinned_image(self, name: str) -> str:
        _, body = self._call("GET", f"/containers/{quote(name)}/json", None, (200,))
        image = (object_from(body) or {}).get("Image")
        if not isinstance(image, str) or IMAGE_ID.fullmatch(image) is None:
            raise VendorFailed("Docker doesn't say which image the container runs")
        _, body = self._call("GET", f"/images/{quote(image, safe='')}/json", None, (200,))
        digests = (object_from(body) or {}).get("RepoDigests")
        named = digests if isinstance(digests, list) else []
        pinned = [each for each in named if is_a_pinned_image(each)]
        if not pinned:
            raise VendorFailed("Docker knows no digest for the image the container runs")
        return min(pinned)

    def create_proof(self, name: str, new: NewProof) -> None:
        body = {
            "Image": new.image,
            "Env": [f"{key}={value}" for key, value in new.environment.items()],
            "Labels": dict(new.labels),
            "HostConfig": {
                "NanoCpus": new.cpu_millicores * NANO_PER_MILLICORE,
                "Memory": new.memory_mib * MIB,
                "MemorySwap": new.memory_mib * MIB,
                "NetworkMode": NO_NETWORK,
                "SecurityOpt": ["no-new-privileges"],
                "PidsLimit": MOST_PROCESSES,
                # Rule 23: a database's log can quote a row, so Docker keeps none of it.
                "LogConfig": {"Type": "none"},
            },
        }
        self._call("POST", "/containers/create?" + urlencode({"name": name}), body, (201,))
