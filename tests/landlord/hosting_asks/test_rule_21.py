"""Rule 21, the restart's part: asking again is safe. A restart asked again with the same ask id
answers as the first did and doesn't restart the app a second time; a restart left unfinished
is couldn't check each time it's asked again, since the hosting may have queued it."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from sds.landlord.journal import JournalError
from tests.landlord.hosting_asks.conftest import restart_body


def test_rule_21_a_restart_asked_again_answers_the_same_and_restarts_once(hosted):
    first = hosted.ask(RESTART_PATH, restart_body())
    again = hosted.ask(RESTART_PATH, restart_body())
    assert first == again
    assert first[0] == 202
    assert hosted.hosting.restarted == ["appuuida1"]


def test_rule_21_another_ask_id_is_another_restart(hosted):
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 202
    assert hosted.ask(RESTART_PATH, restart_body(ask_id="another-made-up-ask"))[0] == 202
    assert hosted.hosting.restarted == ["appuuida1", "appuuida1"]


def test_rule_21_a_restart_left_unfinished_is_couldnt_check_and_never_asked_again(hosted):
    hosted.hosting.failing = True
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 503
    hosted.hosting.failing = False
    assert hosted.ask(RESTART_PATH, restart_body()) == (503, b"")
    assert hosted.hosting.restarted == ["appuuida1"]
    assert hosted.ask(RESTART_PATH, restart_body(ask_id="a-new-made-up-ask"))[0] == 202
    assert hosted.hosting.restarted == ["appuuida1", "appuuida1"]


def test_rule_21_a_restart_whose_record_cant_be_finished_is_never_asked_again(hosted):
    journal = hosted.launches.journal
    write = journal.write_restart

    def fails_once_started(client, ask_id, resource, *, started):
        if started:
            raise JournalError("a restart's record can't be written: OSError")
        write(client, ask_id, resource, started=started)

    journal.write_restart = fails_once_started
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 503
    journal.write_restart = write
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 503
    assert hosted.hosting.restarted == ["appuuida1"]


def test_rule_21_one_ask_id_asked_twice_at_once_restarts_once(hosted):
    restart = hosted.hosting.restart

    def slowly(app):
        time.sleep(0.2)
        restart(app)

    hosted.hosting.restart = slowly
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: hosted.ask(RESTART_PATH, restart_body()), range(2)))
    assert [status for status, _ in replies] == [202, 202]
    assert hosted.hosting.restarted == ["appuuida1"]


def test_rule_21_an_ask_id_asked_again_for_another_app_restarts_nothing(hosted):
    hosted.paths["clients"].write_text(
        hosted.paths["clients"]
        .read_text()
        .replace('a-web-app = "appuuida1"', 'a-web-app = "appuuida1"\na-second-app = "appuuida2"')
    )
    assert hosted.ask(RESTART_PATH, restart_body())[0] == 202
    status, reply = hosted.ask(RESTART_PATH, restart_body(resource="a-second-app"))
    assert status == 400
    assert reply == b""
    assert hosted.hosting.restarted == ["appuuida1"]
    assert json.loads(hosted.ask(RESTART_PATH, restart_body())[1])["resource"] == "a-web-app"
