"""Rule 25, the alert sender's part: it sends one alert, by POST, to alert-hub's ingest path on the
one host its caller gives, and has no other route.

The permit holds the line under the sender: another host, path, or method is refused before
anything is sent.
"""

import pytest

from sds.identity_and_secrets.outbound import Refused
from sds.modules.alert_hub.sender import INGEST_PATH, AlertSender, permit_for


def test_rule_25_the_sender_has_one_method_send_and_no_other():
    public = {name for name in dir(AlertSender) if not name.startswith("_")}
    assert public == {"send"}


def test_rule_25_every_request_is_a_post_to_the_one_path_on_the_one_host(sender, hub, made):
    sender.send(made.ALERT)
    sender.send(made.alert(status="resolved", severity="info"))
    assert len(hub.sent) == 2
    for sent in hub.sent:
        assert sent.method == "POST"
        assert sent.url == f"https://{made.HOST}{INGEST_PATH}"


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("GET", "alerts.example.test", "/v1/alerts"),
        ("PUT", "alerts.example.test", "/v1/alerts"),
        ("DELETE", "alerts.example.test", "/v1/alerts"),
        ("POST", "elsewhere.example.test", "/v1/alerts"),
        ("POST", "alerts.example.test.elsewhere.test", "/v1/alerts"),
        ("POST", "alerts.example.test", "/v1/alerts/"),
        ("POST", "alerts.example.test", "/v1/alerts/1"),
        ("POST", "alerts.example.test", "/v1/admin"),
        ("POST", "alerts.example.test", "/v1/webhook/x"),
        ("POST", "alerts.example.test", "/"),
    ],
)
def test_rule_25_another_method_host_or_path_is_refused_and_sends_nothing(
    outbound, hub, token, made, method, host, path
):
    with pytest.raises(Refused):
        outbound.send(
            method,
            host,
            path,
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for(made.HOST),
            credential=token,
            body=b"{}",
            timeout=made.TIMEOUT,
        )
    assert hub.sent == []


def test_rule_25_a_path_that_resolves_elsewhere_is_refused(outbound, hub, token, made):
    with pytest.raises(Refused):
        outbound.send(
            "POST",
            made.HOST,
            "/v1/alerts/../admin",
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for(made.HOST),
            credential=token,
            body=b"{}",
            timeout=made.TIMEOUT,
        )
    assert hub.sent == []


@pytest.mark.parametrize(
    "host",
    ["", "Alerts.example.test", "alerts.example.test:8443", "alerts", "a/b", None, "a..b"],
)
def test_rule_25_a_host_of_the_wrong_shape_is_refused_when_the_sender_is_built(
    token, outbound, made, host
):
    with pytest.raises(ValueError, match="host"):
        AlertSender(host, token, outbound, timeout=made.TIMEOUT)
