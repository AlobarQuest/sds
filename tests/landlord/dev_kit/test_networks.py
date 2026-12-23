"""The test client's two Docker networks (D-155), and the one every instance shares with the
landlord: `deploy/dev/networks.sh`, run against a fake docker."""

import pytest

CLIENT = "devtest"
RANGE = "10.240.0.0/16"
APPS, INSTANCE, SHARED = "10.240.250.0/24", "10.240.251.0/24", "10.240.249.0/24"
LANDLORD = "sds-landlord"
PROXY = "coolify-proxy"


def run(fakes, *arguments, **environment):
    return fakes.run(
        "networks.sh", *(arguments or (CLIENT, RANGE, APPS, INSTANCE, SHARED)), **environment
    )


def made(ran):
    return [call for call in ran.calls if " create " in call or " connect " in call]


def test_missing_networks_are_made_in_their_subnets_and_joined_to_the_proxy(fakes):
    ran = run(fakes)
    assert ran.code == 0
    assert made(ran) == [
        "docker network create --driver bridge --subnet 10.240.250.0/24"
        f" --label sds.client={CLIENT} --label sds.network=apps sds-{CLIENT}-apps",
        f"docker network connect sds-{CLIENT}-apps {PROXY}",
        "docker network create --driver bridge --subnet 10.240.251.0/24"
        f" --label sds.client={CLIENT} --label sds.network=instance sds-{CLIENT}-instance",
        f"docker network connect sds-{CLIENT}-instance {PROXY}",
        "docker network create --driver bridge --subnet 10.240.249.0/24"
        f" --internal --label sds.network=landlord {LANDLORD}",
    ]
    assert [line["changed"] for line in ran.lines[:-1]] == [True, True, True]
    assert ran.lines[-1]["answer"] == "passed"


def test_networks_in_place_are_left_as_they_are(fakes):
    fakes.network(f"sds-{CLIENT}-apps", APPS, PROXY)
    fakes.network(f"sds-{CLIENT}-instance", INSTANCE, "other", PROXY)
    fakes.network(LANDLORD, SHARED, "landlord-a1", "devtest-instance", "b-instance", internal=True)
    ran = run(fakes)
    assert ran.code == 0
    assert made(ran) == []
    assert [line["changed"] for line in ran.lines[:-1]] == [False, False, False]


def test_a_network_in_place_without_the_proxy_is_joined_to_it(fakes):
    fakes.network(f"sds-{CLIENT}-apps", APPS)
    fakes.network(f"sds-{CLIENT}-instance", INSTANCE, PROXY)
    fakes.network(LANDLORD, SHARED, internal=True)
    ran = run(fakes)
    assert ran.code == 0
    assert made(ran) == [f"docker network connect sds-{CLIENT}-apps {PROXY}"]


def test_a_network_in_another_subnet_is_failed_and_left_as_it_is(fakes):
    fakes.network(f"sds-{CLIENT}-apps", "172.18.0.0/16", PROXY)
    ran = run(fakes)
    assert ran.code == 1
    assert not any(f"sds-{CLIENT}-apps" in call for call in made(ran))
    assert ran.lines[-1]["answer"] == "failed"


@pytest.mark.parametrize(
    "arguments",
    [
        ("Dev_Test", RANGE, APPS, INSTANCE, SHARED),
        ("3m", RANGE, APPS, INSTANCE, SHARED),
        ("a" * 55, RANGE, APPS, INSTANCE, SHARED),
        (CLIENT, RANGE, "10.241.0.0/24", INSTANCE, SHARED),
        (CLIENT, RANGE, APPS, "10.240.0.0/15", SHARED),
        (CLIENT, RANGE, APPS, INSTANCE, "10.241.0.0/24"),
        (CLIENT, RANGE, APPS, APPS, SHARED),
        (CLIENT, RANGE, APPS, INSTANCE, APPS),
        (CLIENT, RANGE, APPS, INSTANCE, INSTANCE),
        (CLIENT, RANGE, "10.240.250.0/23", INSTANCE, SHARED),
        (CLIENT, "10.240.0.0", APPS, INSTANCE, SHARED),
        (CLIENT, RANGE, "10.240.250.7/24", INSTANCE, SHARED),
        (CLIENT, RANGE, APPS, INSTANCE),
    ],
)
def test_arguments_that_dont_fit_are_couldnt_check_and_change_nothing(fakes, arguments):
    ran = run(fakes, *arguments)
    assert ran.code == 3
    assert ran.calls == []
    assert ran.lines[-1]["answer"] == "couldn't check"


@pytest.mark.parametrize("joined", [PROXY, "devtest-member-app", "a-landlord-1"])
def test_a_landlords_network_that_anything_else_is_on_is_failed(fakes, joined):
    fakes.network(LANDLORD, SHARED, "landlord-a1", joined, internal=True)
    ran = run(fakes)
    assert ran.code == 1
    assert not any(LANDLORD in call for call in made(ran))
    assert ran.lines[-1]["answer"] == "failed"


@pytest.mark.parametrize(
    ("container", "image"),
    [
        ("landlord-backup", "made-up:c0"),
        ("stale-instance", "made-up:c0"),
        ("b-instance", "ghcr.io/alobarquest/sds-landlord:c0"),
        ("b-instance", "ghcr.io/alobarquest/sds-instance-made-up:c0"),
    ],
)
def test_a_container_named_like_an_instance_or_the_landlord_is_failed_by_its_image(
    fakes, container, image
):
    fakes.network(LANDLORD, SHARED, container, internal=True)
    fakes.runs(container, image)
    ran = run(fakes)
    assert ran.code == 1
    assert ran.lines[-1]["answer"] == "failed"


def test_a_second_landlord_on_the_landlords_network_is_failed(fakes):
    fakes.network(LANDLORD, SHARED, "landlord-a1", "landlord-b1", internal=True)
    assert run(fakes).code == 1


def test_an_image_docker_cant_read_is_couldnt_check(fakes):
    fakes.network(LANDLORD, SHARED, "landlord-a1", internal=True)
    ran = run(fakes, IMAGE_EXIT="1")
    assert ran.code == 3
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_a_landlords_network_with_a_way_out_is_failed(fakes):
    fakes.network(LANDLORD, SHARED, "landlord-a1")
    ran = run(fakes)
    assert ran.code == 1
    assert ran.lines[-1]["answer"] == "failed"


def test_docker_that_fails_is_couldnt_check(fakes):
    ran = run(fakes, DOCKER_EXIT="1")
    assert ran.code == 3
    assert made(ran) == []
    assert ran.lines[-1]["answer"] == "couldn't check"
