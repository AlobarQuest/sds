"""Rule 23, the logs' part: an app's logs may hold a secret, so the logs' text goes only into the
reply to the client that asked. The landlord's log line names the ask, the client, and the
resource, and never holds the text."""

import json

from sds.identity_and_secrets.landlord_logs import LOGS_PATH
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from tests.landlord.conftest import log_lines
from tests.landlord.hosting_asks.conftest import logs_body, restart_body

MARKER = "zz-made-up-secret-in-the-logs"


def test_rule_23_the_logs_text_is_in_the_reply_and_in_no_log_line(hosted, capsys):
    hosted.hosting.logs = f"started\nconnected with {MARKER}\n"
    status, reply = hosted.ask(LOGS_PATH, logs_body())
    assert status == 200
    assert MARKER in json.loads(reply)["logs"]
    captured = capsys.readouterr()
    assert MARKER not in captured.out + captured.err
    [line] = [each for each in log_lines(captured) if each.get("path") == LOGS_PATH]
    assert (line["client"], line["resource"], line["status"]) == ("client-a", "a-web-app", 200)


def test_rule_23_the_logs_text_is_in_no_log_line_when_the_reply_is_refused(hosted, capsys):
    hosted.hosting.logs = MARKER
    assert hosted.ask(LOGS_PATH, logs_body(resource="b-web-app"))[0] == 403
    assert MARKER not in capsys.readouterr().out


def test_rule_23_a_restarts_log_line_names_the_ask_and_the_resource(hosted, capsys):
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 202
    [line] = [each for each in log_lines(capsys.readouterr()) if each.get("path") == RESTART_PATH]
    assert (line["client"], line["resource"], line["status"]) == ("client-a", "a-web-app", 202)
