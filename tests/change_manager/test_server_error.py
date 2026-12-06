"""Change Manager's answer to an exception nothing else answers: a 500 in the one error shape, with
the request id, and one log line naming the exception's type, with no alert.

The default test client raises what the application raises, so a 500 here means nothing was raised
on.
"""

import pytest
from fastapi.testclient import TestClient

from sds.instance.web.request_ids import HEADER
from tests.change_manager.conftest import Failing, failing_change_manager

TEXT = "made-up failure text"


@pytest.fixture
def client():
    return TestClient(failing_change_manager(TEXT))


def server_error_lines(out):
    return [line for line in out.splitlines() if "server error" in line]


def test_an_unhandled_error_gives_the_one_error_shape_with_the_request_id(client):
    response = client.get("/boom")
    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "the server couldn't complete this request; quote the request id when "
            "you report it",
            "request_id": response.headers[HEADER],
        }
    }
    assert Failing.__name__ not in response.text
    assert TEXT not in response.text


def test_the_log_line_names_the_type_the_route_and_the_request_id(client, capsys):
    response = client.get("/boom")
    [line] = server_error_lines(capsys.readouterr().out)
    assert f"error_type={Failing.__name__}" in line
    assert "route=/boom" in line
    assert "method=GET" in line
    assert f"request_id={response.headers[HEADER]}" in line
    assert TEXT not in line


def test_live_logs_no_server_error(client, capsys):
    assert client.get("/health/live").status_code == 200
    assert server_error_lines(capsys.readouterr().out) == []
