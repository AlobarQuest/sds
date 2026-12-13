"""Rule 25, the running-commit station's part: a call reads only the host and path its ask
names."""

from tests.modules.running_commit.conftest import HOST
from tests.modules.running_commit.station.conftest import running_commit_call


def test_rule_25_the_station_sends_one_get_to_the_asked_host_and_path_alone(station, app):
    host, path = "status." + HOST, "/version"
    station.call(running_commit_call(host, path))
    assert [(sent.method, sent.host, sent.path) for sent in app.sent] == [("GET", host, path)]
