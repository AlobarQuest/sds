"""Rule 21, the web application's part: a server error is raised as one firing alert, keyed so that
a repeated cause is one open alert, and a send that fails never changes the answer.
"""

import asyncio
import json
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.application import web_application
from sds.instance.web.server_errors import ServerErrorAlarm
from sds.modules.alert_hub.sender import AlertSender

UNUSED = "postgresql+psycopg://unused.example.test/sds_test_unused"
ACCEPTED = json.dumps(
    {"status": "accepted", "id": "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d", "outcome": "created"}
).encode()


def test_rule_21_an_unhandled_error_sends_one_firing_alert(client, hub):
    response = client.get("/boom")
    assert response.status_code == 500
    [sent] = hub.sent
    assert sent["key"] == "sds:server-error:/boom:Failing"
    assert sent["status"] == "firing"
    assert sent["severity"] == "critical"
    assert sent["kind"] == "alert"


def test_rule_21_two_requests_failing_the_same_way_send_the_same_key(client, hub, body):
    first = client.get("/boom")
    second = client.get("/boom")
    assert [sent["key"] for sent in hub.sent] == ["sds:server-error:/boom:Failing"] * 2
    assert body(first)["request_id"] != body(second)["request_id"]


def test_rule_21_the_key_holds_no_request_id(client, hub, body):
    request_id = body(client.get("/boom"))["request_id"]
    [sent] = hub.sent
    assert request_id not in sent["key"]
    assert request_id in sent["message"]


def test_rule_21_the_route_template_and_not_the_path_keys_the_alert(client, hub):
    client.get("/items/first")
    client.get("/items/second")
    assert [sent["key"] for sent in hub.sent] == ["sds:server-error:/items/name:Failing"] * 2
    assert not any("first" in json.dumps(sent) for sent in hub.sent)


def test_rule_21_an_error_before_any_route_matched_is_keyed_unmatched(sender, error_setup, hub):
    class Early(Exception):
        pass

    async def raising(scope, receive, send):
        raise Early("made-up failure")

    response = TestClient(ServerErrorAlarm(raising, sender, error_setup)).get("/anything")
    assert response.status_code == 500
    [sent] = hub.sent
    assert sent["key"] == "sds:server-error:unmatched:Early"


def test_rule_21_the_alarm_never_sends_a_resolved_alert(client, hub):
    for path in ("/boom", "/items/a", "/boom"):
        client.get(path)
    assert len(hub.sent) == 3
    assert {sent["status"] for sent in hub.sent} == {"firing"}


def test_rule_21_a_request_that_succeeds_sends_nothing(client, hub):
    assert client.get("/health/live").status_code == 200
    assert client.get("/missing").status_code == 404
    assert hub.sent == []


def test_rule_21_a_sender_that_couldnt_send_still_gives_the_500(client, hub, body, capsys):
    hub.raises = NoAnswer("made-up: no answer")
    response = client.get("/boom")
    assert response.status_code == 500
    assert body(response)["code"] == "internal_error"
    [line] = [line for line in capsys.readouterr().out.splitlines() if "not alerted" in line]
    assert "couldn't send" in line
    assert f"request_id={body(response)['request_id']}" in line


def test_rule_21_an_alert_hub_that_refused_still_gives_the_500(client, hub, capsys):
    hub.reply = Reply(413, json.dumps({"error": "too_large"}).encode())
    assert client.get("/boom").status_code == 500
    out = capsys.readouterr().out
    assert "server error not alerted" in out
    assert "refused" in out


def test_rule_21_a_setup_that_raises_still_gives_the_500(client_with, broken_setup, hub, capsys):
    response = client_with(broken_setup).get("/boom")
    assert response.status_code == 500
    assert hub.sent == []
    out = capsys.readouterr().out
    assert "the alert's setup or sender raised LookupError" in out


def test_rule_21_the_body_is_the_same_whatever_alert_hub_does(client, hub, body):
    answered = [body(client.get("/boom"))]
    hub.raises = NoAnswer("made-up: no answer")
    answered.append(body(client.get("/boom")))
    hub.raises = None
    hub.reply = Reply(401, b"{}")
    answered.append(body(client.get("/boom")))
    without_ids = [{k: v for k, v in one.items() if k != "request_id"} for one in answered]
    assert without_ids == [without_ids[0]] * 3


def test_rule_21_an_error_after_the_response_started_is_still_alerted(client, hub, capsys):
    response = client.get("/stream")
    assert response.status_code == 200
    assert response.content == b"started"
    [sent] = hub.sent
    assert sent["key"] == "sds:server-error:/stream:Failing"
    assert "server error" in capsys.readouterr().out


def test_rule_21_the_alert_is_sent_off_the_threads_that_run_the_routes(error_setup):
    threads = []

    def made_up_alert_hub(method, url, headers, body, timeout):
        threads.append(threading.current_thread().name)
        return Reply(202, ACCEPTED)

    sender = AlertSender(
        "alerts.example.test",
        SecretValue("made-up-alert-hub-token-for-tests"),
        Outbound(made_up_alert_hub, sleep=lambda seconds: None),
        timeout=5.0,
    )
    application = web_application(None, create_engine(UNUSED), sender, error_setup)

    @application.get("/sync-boom")
    def sync_boom():
        threads.append(threading.current_thread().name)
        raise RuntimeError("made-up failure")

    assert TestClient(application).get("/sync-boom").status_code == 500
    route_thread, alert_thread = threads
    assert alert_thread.startswith("server-error-alert")
    assert not route_thread.startswith("server-error-alert")


def test_rule_21_the_alert_still_goes_when_the_500_cant_be_sent(sender, error_setup, hub):
    async def raising(scope, receive, send):
        raise RuntimeError("made-up failure")

    async def broken_send(message):
        raise OSError("made-up: the connection is gone")

    async def receive():
        return {"type": "http.disconnect"}

    alarm = ServerErrorAlarm(raising, sender, error_setup)
    scope = {"type": "http", "method": "GET", "path": "/x", "headers": []}
    with pytest.raises(OSError):
        asyncio.run(alarm(scope, receive, broken_send))
    [sent] = hub.sent
    assert sent["key"] == "sds:server-error:unmatched:RuntimeError"
