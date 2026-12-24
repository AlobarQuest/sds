"""Rule 33, the takeover's part: the throwaway container runs the image its source runs, pinned by
its digest, on no network, with limits, and holds no credential."""

import json

import pytest

from sds.checks.result import Answer
from sds.landlord.docker import API
from sds.landlord.docker_proof import NewProof, ProvingDocker
from sds.landlord.vendors import VendorFailed
from tests.landlord.take_over.conftest import IMAGE

IMAGE_ID = "sha256:" + "12" * 32


def container(image=IMAGE_ID):
    return 200, json.dumps({"Image": image, "Config": {"Image": "postgres:16"}}).encode()


def image(*digests):
    return 200, json.dumps({"Id": IMAGE_ID, "RepoDigests": list(digests)}).encode()


def test_rule_33_the_image_is_the_one_the_container_runs_by_its_digest(docker_api):
    docker_api.replies += [container(), image("not pinned", IMAGE)]
    assert ProvingDocker(docker_api.path).pinned_image("newdbuuid1") == IMAGE
    assert [asked[:2] for asked in docker_api.asked] == [
        ("GET", f"{API}/containers/newdbuuid1/json"),
        ("GET", f"{API}/images/sha256%3A{'12' * 32}/json"),
    ]


@pytest.mark.parametrize(
    "replies", [[container("postgres:16")], [container(), image()], [(404, b"")]]
)
def test_rule_33_an_image_with_no_digest_fails(docker_api, replies):
    docker_api.replies += replies
    with pytest.raises(VendorFailed):
        ProvingDocker(docker_api.path).pinned_image("newdbuuid1")


def test_rule_33_the_throwaway_container_has_no_network_and_its_limits(docker_api):
    docker_api.replies.append((201, b"{}"))
    new = NewProof(IMAGE, {"POSTGRES_USER": "postgres"}, {"made-up": "label"}, 500, 256)
    ProvingDocker(docker_api.path).create_proof("proof-x", new)
    [(method, path, body)] = docker_api.asked
    sent = json.loads(body)
    assert (method, path) == ("POST", f"{API}/containers/create?name=proof-x")
    assert (sent["Image"], sent["Env"]) == (IMAGE, ["POSTGRES_USER=postgres"])
    # The image starts as it says itself.
    assert not {"Entrypoint", "Cmd", "Volumes"} & set(sent)
    host = sent["HostConfig"]
    assert host["NetworkMode"] == "none"
    assert (host["NanoCpus"], host["Memory"]) == (500_000_000, 256 * 1024 * 1024)
    assert host["MemorySwap"] == host["Memory"]
    assert host["LogConfig"] == {"Type": "none"}
    assert not {"Binds", "Mounts", "PortBindings"} & set(host)


def test_rule_33_a_run_makes_its_container_from_the_sources_image(taking):
    made = []
    real = taking.docker.create_proof

    def create(name, new):
        made.append(new)
        real(name, new)

    taking.docker.create_proof = create
    assert taking.run().answer is Answer.PASSED
    [new] = made
    assert new.image == IMAGE
    assert new.cpu_millicores and new.memory_mib
    assert set(new.environment) == {"POSTGRES_USER", "POSTGRES_HOST_AUTH_METHOD"}
