"""The instance's server-error alerts: one key for each route and exception type, which alert-hub
takes, and critical."""

from sds.instance.alert_keys import ServerErrorAlerts
from sds.modules.alert_hub.alert import Alert

SETUP = ServerErrorAlerts("made-up instance")


def test_a_server_errors_key_is_one_alert_hub_takes_and_says_which_route_and_type():
    key = SETUP.key("/works/{work}/record", "ValueError")
    Alert(
        key=key, severity=SETUP.severity("/", "ValueError"), status="firing", title="t", message="m"
    )
    assert key == SETUP.key("/works/{work}/record", "ValueError")
    assert key != SETUP.key("/works/{work}/record", "KeyError")
    assert key != SETUP.key("/answers", "ValueError")
    assert key != ServerErrorAlerts("another instance").key("/works/{work}/record", "ValueError")


def test_a_server_error_is_critical():
    assert SETUP.severity("/answers", "ValueError") == "critical"
