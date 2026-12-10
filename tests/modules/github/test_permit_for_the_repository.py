"""The permit for the read of the repository itself: exactly one GET, of the repository's path."""

import pytest

from sds.modules.github.repository import API_HOST, Repository, permit_for_the_repository

REPO = "/repos/example-owner/example-app"


def test_the_permit_allows_a_get_of_the_repositorys_path():
    permit = permit_for_the_repository(Repository("example-owner", "example-app"))
    assert permit("GET", API_HOST, REPO) is True


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("POST", API_HOST, REPO),
        ("PATCH", API_HOST, REPO),
        ("DELETE", API_HOST, REPO),
        ("GET", "elsewhere.example", REPO),
        ("GET", API_HOST, f"{REPO}/"),
        ("GET", API_HOST, f"{REPO}/git/ref/heads/main"),
        ("GET", API_HOST, f"{REPO}/pulls/7"),
        ("GET", API_HOST, "/repos/example-owner/other-app"),
        ("GET", API_HOST, "/repos/other-owner/example-app"),
        ("GET", API_HOST, f"{REPO}-2"),
        ("GET", API_HOST, "/user"),
    ],
)
def test_the_permit_refuses_anything_else(method, host, path):
    permit = permit_for_the_repository(Repository("example-owner", "example-app"))
    assert permit(method, host, path) is False
