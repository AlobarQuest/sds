"""Rule 18, the restart's and the logs' part: the landlord restarts an app, or reads an app's or a
database's logs, only for a name on the asking client's own list, on its own knowledge. Another
client's resource, a name not on the list, and a client taken off the list each get the one
refusal, and the hosting is asked nothing."""

import json

import pytest

from sds.identity_and_secrets.landlord_logs import LOGS_PATH
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from tests.landlord.hosting_asks.conftest import (
    REFUSAL,
    logs_body,
    restart_body,
    take_off_the_list,
)


@pytest.mark.parametrize("name", ["b-web-app", "b-database", "made-up-app", "a-web", "a-database"])
def test_rule_18_a_restart_of_anything_but_one_of_the_clients_apps_is_refused(hosted, name):
    status, reply = hosted.ask(RESTART_PATH, restart_body(resource=name))
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert hosted.hosting.restarted == []


@pytest.mark.parametrize("name", ["b-web-app", "b-database", "made-up-app", "a-web"])
def test_rule_18_logs_of_anything_but_the_clients_app_or_database_are_refused(hosted, name):
    status, reply = hosted.ask(LOGS_PATH, logs_body(resource=name))
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert hosted.hosting.logs_read == []


def test_rule_18_a_client_taken_off_the_list_restarts_nothing_and_reads_no_logs(hosted):
    take_off_the_list(hosted, "client-a")
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 403
    assert hosted.ask(LOGS_PATH, logs_body())[0] == 403
    assert hosted.ask(LOGS_PATH, logs_body(resource="a-database"))[0] == 403
    assert (hosted.hosting.restarted, hosted.hosting.logs_read) == ([], [])


def test_rule_18_a_restart_asked_again_after_the_client_is_taken_off_the_list_is_refused(hosted):
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 202
    take_off_the_list(hosted, "client-a")
    status, reply = hosted.ask(RESTART_PATH, restart_body())
    assert (status, json.loads(reply)) == (403, REFUSAL)
    assert hosted.hosting.restarted == ["appuuida1"]
