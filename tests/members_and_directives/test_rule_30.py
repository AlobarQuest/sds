"""Rule 30, the footprint's Release part: what onboarding kept is checked before it's used.

The footprint is onboarding's, read from storage, so it arrives from outside this code. Each fact
is checked when the part is built: the member, the landlord's name for the app, and the host and
path where the app reports its running commit. A refusal names what's wrong, never the value.
"""

import pytest

from sds.members_and_directives.footprint import Deploys, DoesntDeploy

# Distinctive, so a test can show a refusal repeats no value.
MARKED = "marked-zq"


def deploys(member, app="app-a-web", host="app-a.example.com", path="/version"):
    return Deploys(
        member=member,
        app=app,
        running_commit_host=host,
        running_commit_path=path,
        health_host="app-a.example.com",
        health_path="/health",
    )


def assert_repeats_nothing(refusal: pytest.ExceptionInfo[ValueError], wrong: object) -> None:
    text = str(refusal.value)
    assert MARKED not in text
    assert repr(wrong) not in text
    if isinstance(wrong, str) and wrong.strip():
        assert wrong.strip() not in text


@pytest.mark.parametrize("wrong", ["app-a", None, MARKED])
def test_rule_30_a_part_that_deploys_is_for_a_member(wrong):
    with pytest.raises(ValueError, match="a footprint's Release part is for a member") as refused:
        deploys(wrong, app=MARKED)
    assert_repeats_nothing(refused, wrong)


@pytest.mark.parametrize("wrong", ["app-a", None, MARKED])
def test_rule_30_a_part_that_doesnt_deploy_is_for_a_member(wrong):
    with pytest.raises(ValueError, match="a footprint's Release part is for a member") as refused:
        DoesntDeploy(wrong)
    assert_repeats_nothing(refused, wrong)


@pytest.mark.parametrize(
    "wrong", ["App-A-Web", "", "a" * 64, "-app", "app-", "app_a", "app a", None, 7, b"app-a-web"]
)
def test_rule_30_the_app_is_a_name_the_landlord_gives(member, wrong):
    with pytest.raises(
        ValueError, match="a footprint's app isn't a name the landlord gives"
    ) as refused:
        deploys(member, app=wrong, host=f"{MARKED}.example.com", path=f"/{MARKED}")
    assert_repeats_nothing(refused, wrong)


@pytest.mark.parametrize(
    "wrong",
    ["localhost", "App-A.example.com", "app-a.example.com.", "app a.example.com", "", None, 7],
)
def test_rule_30_the_running_commit_host_is_a_host(member, wrong):
    with pytest.raises(
        ValueError, match="a footprint's running commit host isn't a host"
    ) as refused:
        deploys(member, app=MARKED, host=wrong, path=f"/{MARKED}")
    assert_repeats_nothing(refused, wrong)


@pytest.mark.parametrize("wrong", ["version", "/a version", "/100%", "", None, 7])
def test_rule_30_the_running_commit_path_is_a_path(member, wrong):
    with pytest.raises(
        ValueError, match="a footprint's running commit path isn't a path"
    ) as refused:
        deploys(member, app=MARKED, host=f"{MARKED}.example.com", path=wrong)
    assert_repeats_nothing(refused, wrong)


def test_rule_30_a_longest_landlord_name_and_a_path_with_an_escape_are_taken(member):
    part = deploys(member, app="a" * 63, path="/health/commit%20now")
    assert (part.app, part.running_commit_path) == ("a" * 63, "/health/commit%20now")
