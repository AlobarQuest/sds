"""Rule 25, the health read's part: the read acts only on the app its caller names.

Each read sends one GET, to the host and path the reader was made with, and nothing else.
"""

import json

from sds.modules.health.call import ask, asked
from sds.modules.health.reader import HealthReader
from tests.modules.health.conftest import HOST, PATH, TIMEOUT


def test_rule_25_a_read_sends_one_get_to_its_host_and_path_alone(outbound, app):
    path = "/healthz"
    HealthReader(HOST, path, outbound, timeout=TIMEOUT).read()
    assert [(sent.method, sent.host, sent.path) for sent in app.sent] == [("GET", HOST, path)]


def test_rule_25_the_call_asks_for_the_named_host_and_path_and_nothing_else():
    assert json.loads(ask(HOST, PATH)) == {"host": HOST, "path": PATH}
    assert asked(ask(HOST, PATH)) == (HOST, PATH)
