"""The footprint's Release part: an app deploys, with its name and address, or it doesn't."""

from collections.abc import Callable
from dataclasses import FrozenInstanceError

import pytest

from sds.members_and_directives.footprint import Deploys, DoesntDeploy


def deploys(member, app="app-a-web", host="app-a.example.com", path="/version"):
    return Deploys(member=member, app=app, running_commit_host=host, running_commit_path=path)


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
