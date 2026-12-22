"""The Docker fake refuses what Docker refuses: a network a container is still attached to stays."""

import pytest

from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import started


def test_a_network_with_a_container_attached_isnt_removed(landlord, docker):
    launch = started(landlord)
    with pytest.raises(VendorFailed):
        docker.remove_network(launch)
    assert launch in docker.networks_ and docker.containers_[launch].networks == [launch]
    docker.disconnect(launch, launch)
    docker.remove_network(launch)
    assert launch not in docker.networks_
