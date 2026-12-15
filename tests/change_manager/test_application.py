"""Change Manager's application skeleton: live names the build, every reply has a fresh request id,
an unknown path gives the one error shape, and there's no docs or schema route."""

import re

import pytest
from fastapi.testclient import TestClient

from sds.instance.build_commit import COMMIT_FIELD
from tests.change_manager.conftest import inert_change_manager

REQUEST_ID = re.compile(r"[0-9a-f]{32}")
BUILD = "build-made-up-1"


@pytest.fixture
def client():
    return TestClient(inert_change_manager(BUILD))


def test_live_names_the_build(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live", "build": BUILD}


def test_live_says_none_when_the_build_is_unknown():
    response = TestClient(inert_change_manager(None)).get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live", "build": None}


def test_version_names_the_builds_commit_in_the_field_the_model_names(client):
    response = client.get("/version")
    assert response.status_code == 200
    assert response.json() == {COMMIT_FIELD: BUILD}


def test_version_says_none_when_the_build_is_unknown():
    response = TestClient(inert_change_manager(None)).get("/version")
    assert response.json() == {COMMIT_FIELD: None}


@pytest.mark.parametrize("build", ["", "  ", 42])
def test_a_build_that_isnt_a_name_refuses(build):
    with pytest.raises(ValueError, match="a build is a name"):
        inert_change_manager(build)


def test_every_reply_has_a_fresh_request_id_and_a_given_one_is_refused(client):
    given = "a" * 32
    first = client.get("/health/live", headers={"X-Request-ID": given})
    second = client.get("/nothing-here")
    ids = [first.headers["X-Request-ID"], second.headers["X-Request-ID"]]
    assert all(REQUEST_ID.fullmatch(one) for one in ids)
    assert given not in ids
    assert ids[0] != ids[1]


def test_an_unknown_path_gives_the_one_error_shape(client):
    response = client.get("/nothing-here")
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not Found",
            "request_id": response.headers["X-Request-ID"],
        }
    }


def test_a_method_live_doesnt_take_gives_the_one_error_shape(client):
    response = client.post("/health/live")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert response.headers["Allow"] == "GET"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/health/ready"])
def test_no_docs_schema_or_ready_route(client, path):
    assert client.get(path).status_code == 404
