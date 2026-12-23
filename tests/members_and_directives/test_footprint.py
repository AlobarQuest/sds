"""The footprint's Release part: an app deploys, with its name and address, or it doesn't; and its
databases, those ready to be backed up and those not."""

from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace

import pytest

from sds.members_and_directives.footprint import Databases, Deploys, DoesntDeploy


def deploys(
    member,
    app="app-a-web",
    host="app-a.example.com",
    path="/version",
    health_host="app-a.example.com",
    health_path="/health",
):
    return Deploys(
        member=member,
        app=app,
        running_commit_host=host,
        running_commit_path=path,
        health_host=health_host,
        health_path=health_path,
    )


def by_position(kind: Callable[..., object], *parts: object) -> object:
    """Builds `kind` from `parts` by position, as an unchecked caller might."""
    return kind(*parts)


def test_an_app_that_deploys_keeps_its_name_and_address(member):
    part = deploys(member)
    assert (part.member, part.app, part.running_commit_host, part.running_commit_path) == (
        member,
        "app-a-web",
        "app-a.example.com",
        "/version",
    )


def test_an_app_that_doesnt_deploy_keeps_only_its_member(member):
    assert DoesntDeploy(member).member is member


def test_a_part_that_doesnt_deploy_cant_be_given_an_address(member):
    with pytest.raises(TypeError):
        by_position(DoesntDeploy, member, "app-a.example.com", "/version")
    with pytest.raises(TypeError):
        DoesntDeploy(**{"member": member, "running_commit_host": "app-a.example.com"})


def test_a_part_that_deploys_cant_be_built_without_its_name_and_address(member):
    with pytest.raises(TypeError):
        Deploys(**{"member": member})
    with pytest.raises(TypeError):
        Deploys(**{"member": member, "app": "app-a-web"})


def test_a_part_that_deploys_takes_its_fields_by_name(member):
    with pytest.raises(TypeError):
        by_position(Deploys, member, "app-a-web", "app-a.example.com", "/version")


def test_neither_part_can_be_changed(member):
    with pytest.raises(FrozenInstanceError):
        setattr(deploys(member), "app", "app-b-web")
    with pytest.raises(FrozenInstanceError):
        setattr(DoesntDeploy(member), "member", member)


# Distinctive, so a test can show a refusal repeats no value.
MARKED = "marked-hq"


def test_an_app_that_deploys_keeps_its_health_address(member):
    part = deploys(member, health_host="status.app-a.example.com", health_path="/api/health")
    assert (part.health_host, part.health_path) == ("status.app-a.example.com", "/api/health")


def test_a_part_that_deploys_cant_be_built_without_its_health_address(member):
    given = {
        "member": member,
        "app": "app-a-web",
        "running_commit_host": "app-a.example.com",
        "running_commit_path": "/version",
    }
    with pytest.raises(TypeError):
        Deploys(**given)
    with pytest.raises(TypeError):
        Deploys(**given, health_host="app-a.example.com")
    with pytest.raises(TypeError):
        Deploys(**given, health_path="/health")


@pytest.mark.parametrize(
    "wrong",
    [
        "localhost",
        f"{MARKED}.example.com:8443",
        "App-A.example.com",
        f"{MARKED} a.com",
        "",
        None,
        7,
    ],
)
def test_a_health_host_that_isnt_a_host_is_refused_naming_the_fact(member, wrong):
    with pytest.raises(ValueError, match="a footprint's health host isn't a host") as refused:
        deploys(member, health_host=wrong, health_path=f"/{MARKED}")
    assert MARKED not in str(refused.value)


@pytest.mark.parametrize(
    "wrong", [f"{MARKED}", f"/a {MARKED}", f"/{MARKED}?full=1", "/100%", "", None, 7]
)
def test_a_health_path_that_isnt_a_path_is_refused_naming_the_fact(member, wrong):
    with pytest.raises(ValueError, match="a footprint's health path isn't a path") as refused:
        deploys(member, health_host=f"{MARKED}.example.com", health_path=wrong)
    assert MARKED not in str(refused.value)


@pytest.mark.parametrize("wrong", [{"off": ("Deploy",)}, {"off": None}, {"not_deployed_yet": 1}])
def test_what_is_off_and_whether_its_deployed_are_of_their_types(member, wrong):
    with pytest.raises(ValueError, match="footprint"):
        replace(deploys(member), **wrong)


def test_databases_not_ready_are_among_the_members_and_the_rest_are_ready(member):
    assert Databases(member, ("db-1", "db-2"), ("db-2",)).ready == ("db-1",)
    with pytest.raises(ValueError, match="among"):
        Databases(member, ("db-1",), ("db-2",))
