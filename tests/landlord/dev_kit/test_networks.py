"""The test client's two Docker networks (D-155): `deploy/dev/networks.sh`, run against a fake
docker."""

import pytest

CLIENT = "devtest"
RANGE = "10.240.0.0/16"
APPS, INSTANCE = "10.240.250.0/24", "10.240.251.0/24"
PROXY = "coolify-proxy"


def run(fakes, *arguments, **environment):
    return fakes.run("networks.sh", *(arguments or (CLIENT, RANGE, APPS, INSTANCE)), **environment)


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
    ]
    assert [line["changed"] for line in ran.lines[:-1]] == [True, True]
    assert ran.lines[-1]["answer"] == "passed"


def test_networks_in_place_are_left_as_they_are(fakes):
    fakes.network(f"sds-{CLIENT}-apps", APPS, PROXY)
    fakes.network(f"sds-{CLIENT}-instance", INSTANCE, "other", PROXY)
    ran = run(fakes)
    assert ran.code == 0
    assert made(ran) == []
    assert [line["changed"] for line in ran.lines[:-1]] == [False, False]


def test_a_network_in_place_without_the_proxy_is_joined_to_it(fakes):
    fakes.network(f"sds-{CLIENT}-apps", APPS)
    fakes.network(f"sds-{CLIENT}-instance", INSTANCE, PROXY)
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
        ("Dev_Test", RANGE, APPS, INSTANCE),
        (CLIENT, RANGE, "10.241.0.0/24", INSTANCE),
        (CLIENT, RANGE, APPS, "10.240.0.0/15"),
        (CLIENT, RANGE, APPS, APPS),
        (CLIENT, RANGE, "10.240.250.0/23", INSTANCE),
        (CLIENT, "10.240.0.0", APPS, INSTANCE),
        (CLIENT, RANGE, "10.240.250.7/24", INSTANCE),
        (CLIENT, RANGE, APPS),
    ],
)
def test_arguments_that_dont_fit_are_couldnt_check_and_change_nothing(fakes, arguments):
    ran = run(fakes, *arguments)
    assert ran.code == 3
    assert ran.calls == []
    assert ran.lines[-1]["answer"] == "couldn't check"


def test_docker_that_fails_is_couldnt_check(fakes):
    ran = run(fakes, DOCKER_EXIT="1")
    assert ran.code == 3
    assert made(ran) == []
    assert ran.lines[-1]["answer"] == "couldn't check"
