"""Rule 21, the backup's part: asking again is safe. A backup asked again with the same ask id
gives the first reply and dumps nothing again; one that failed is tried whole again."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

from sds.landlord import backup_turns
from tests.landlord.backups.conftest import backup_body
from tests.landlord.conftest import log_lines


def test_rule_21_a_backup_asked_again_gives_the_first_reply_and_dumps_once(backing):
    first = backing.ask(backup_body())
    backing.running.launches.now.move(3600)
    again = backing.ask(backup_body())
    assert first == again
    assert first[0] == 200
    assert backing.dumped == ["dbuuida1"]
    assert len(backing.storage.buckets["sds-client-a"]) == 1


def test_rule_21_another_ask_id_is_another_backup(backing):
    first = json.loads(backing.ask(backup_body())[1])
    backing.running.launches.now.move(86400)
    second = json.loads(backing.ask(backup_body(ask_id="another-made-up-backup"))[1])
    assert first["key"] != second["key"]
    assert backing.dumped == ["dbuuida1", "dbuuida1"]
    assert set(backing.storage.buckets["sds-client-a"]) == {first["key"], second["key"]}


def test_rule_21_a_backup_that_failed_is_tried_again_whole(backing):
    backing.storage.failing.add("put")
    assert backing.ask(backup_body())[0] == 503
    backing.storage.failing.clear()
    assert backing.ask(backup_body())[0] == 200
    assert backing.dumped == ["dbuuida1", "dbuuida1"]


def test_rule_21_one_ask_id_asked_twice_at_once_dumps_once(backing):
    put = backing.storage.put

    def slowly(*arguments):
        time.sleep(0.2)
        put(*arguments)

    backing.storage.put = slowly
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: backing.ask(backup_body()), range(2)))
    assert replies[0] == replies[1]
    assert replies[0][0] == 200
    assert backing.dumped == ["dbuuida1"]


def test_rule_21_an_ask_id_asked_again_for_another_database_dumps_nothing(backing):
    backing.running.launches.journal.write_created(
        "a-second-database",
        {"client": "client-a", "kind": "database", "uuid": "dbuuida2"}
        | {"cpu_millicores": 1, "memory_mib": 1},
    )
    assert backing.ask(backup_body())[0] == 200
    assert backing.ask(backup_body(resource="a-second-database")) == (400, b"")
    assert backing.dumped == ["dbuuida1"]


def test_rule_21_two_clients_backups_never_run_at_once(backing):
    running, most = [], []

    def slowly(root, arguments):
        running.append(1)
        most.append(len(running))
        time.sleep(0.2)
        running.pop()
        return 0, backing.dump

    backing.docker.programs["sh"] = slowly
    asks = [("a-database", "client-a"), ("b-database", "client-b")]
    with ThreadPoolExecutor(2) as pool:
        replies = list(
            pool.map(lambda each: backing.ask(backup_body(resource=each[0]), client=each[1]), asks)
        )
    assert [status for status, _ in replies] == [200, 200]
    assert most == [1, 1]


def test_rule_21_a_backup_that_cant_start_in_time_is_couldnt_check_and_safe_to_ask_again(
    backing, monkeypatch, capsys
):
    monkeypatch.setattr(backup_turns, "WAIT_SECONDS", 0.05)
    with backing.running.launches.lock(backup_turns.LOCK):
        assert backing.ask(backup_body()) == (503, b"")
        assert (backing.dumped, backing.storage.calls) == ([], [])
    [line] = log_lines(capsys.readouterr())
    assert line["reason"] == backup_turns.ANOTHER_RUNS
    assert backing.ask(backup_body())[0] == 200
    assert backing.dumped == ["dbuuida1"]


def test_rule_21_a_stored_backup_is_answered_while_another_runs(backing):
    first = backing.ask(backup_body())
    with backing.running.launches.lock(backup_turns.LOCK):
        assert backing.ask(backup_body()) == first


def test_rule_21_a_slow_clean_up_keeps_no_other_backup_waiting(backing):
    held = []
    keys = backing.storage.keys

    def looking(*arguments):
        held.append(backing.running.launches.lock(backup_turns.LOCK).locked())
        return keys(*arguments)

    backing.storage.keys = looking
    assert backing.ask(backup_body())[0] == 200
    assert held == [False]
