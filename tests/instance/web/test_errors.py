"""Every error the application gives has one shape, and every response a fresh request id."""

import re

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from sds.instance.web.application import web_application

REQUEST_ID = re.compile(r"[0-9a-f]{32}")


def test_an_unhandled_error_answers_the_error_shape_with_the_request_id(client, body):
    response = client.get("/boom")
    assert response.status_code == 500
    error = body(response)
    assert error["code"] == "internal_error"
    assert error["message"]
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_an_unknown_path_answers_the_error_shape(client, body):
    response = client.get("/nothing-here")
    assert response.status_code == 404
    error = body(response)
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_a_method_the_route_doesnt_take_keeps_its_allow_header(client, body):
    response = client.post("/health/live")
    assert response.status_code == 405
    assert body(response)["code"] == "method_not_allowed"
    assert response.headers["Allow"] == "GET"


def test_a_refusal_the_router_doesnt_give_is_coded_by_its_number(application, body):
    @application.get("/teapot")
    def teapot():
        raise HTTPException(418, detail="made-up detail")

    response = TestClient(application).get("/teapot")
    assert response.status_code == 418
    assert body(response)["code"] == "http_418"
    assert "made-up detail" not in response.text


def test_an_invalid_request_answers_the_error_shape(client, body):
    response = client.get("/takes-a-number", params={"n": "not a number"})
    assert response.status_code == 422
    assert body(response)["code"] == "invalid_request"
    assert "not a number" not in response.text


def test_every_request_gets_a_fresh_id(client):
    ids = [client.get("/health/live").headers["X-Request-ID"] for _ in range(3)]
    assert len(set(ids)) == 3
    assert all(REQUEST_ID.fullmatch(one) for one in ids)


def test_an_id_the_caller_sends_is_never_used(client, body):
    given = "0b6f3c1e2d4a4f5b9c8d7e6f5a4b3c2d"
    response = client.get("/nothing-here", headers={"X-Request-ID": given})
    assert response.headers["X-Request-ID"] != given
    assert body(response)["request_id"] == response.headers["X-Request-ID"]


def test_the_docs_and_schema_routes_are_off(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_an_environment_variable_cant_turn_on_fastapis_telemetry(monkeypatch, sender, error_setup):
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    application = web_application(
        None, create_engine("postgresql+psycopg://unused.example.test/x"), sender, error_setup
    )
    # FastAPI keeps its telemetry's configuration here; it has no public reader.
    telemetry = application._telemetry
    assert telemetry.get("auto_configure") is False
    assert [telemetry.get(part) for part in ("tracing", "metrics", "logs")] == [False] * 3


def test_a_build_that_names_nothing_is_refused(sender, error_setup):
    engine = create_engine("postgresql+psycopg://unused.example.test/x")
    for build in ("", "  "):
        with pytest.raises(ValueError, match="a build is a name"):
            web_application(build, engine, sender, error_setup)
