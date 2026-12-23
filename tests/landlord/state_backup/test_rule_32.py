"""Rule 32, the state copy's part: with no `[landlord]` table there's no copy, and the health answer
says so, never that it passed. It stops nothing: not the health, and not a client's backup."""

import json

import pytest

from sds.landlord.readiness import readiness_of
from tests.landlord.backups.conftest import backup_body
from tests.landlord.conftest import check_all_but_the_firewall, log_lines


@pytest.fixture(params=["no table", "no file"])
def none_set(copying, request):
    text = copying.buckets.read_text()
    copying.buckets.write_text(text[: text.index("\n[landlord]")])
    if request.param == "no file":
        copying.buckets.unlink()
    return copying


def _said_of_the_state(running):
    status, body = running.ask("/health/ready", None, method="GET", credential="")
    return status, json.loads(body)["state_backup"]


def test_rule_32_with_no_table_the_health_says_no_backup_and_no_check_fails_for_it(none_set):
    none_set.copies.copy_when_due()
    check_all_but_the_firewall(none_set.running.served)
    assert none_set.copies.look() is None
    assert _said_of_the_state(none_set.running)[1] == "no backup"
    assert "state_backup" not in readiness_of(none_set.running.served).checks
    assert none_set.storage.calls == []


def test_rule_32_with_no_table_the_log_says_so_once(none_set, capsys):
    none_set.copies.copy_when_due()
    none_set.copies.copy_when_due()
    [line] = log_lines(capsys.readouterr())
    assert line["event"] == "the landlord's state has no backup"


def test_rule_32_with_no_table_a_clients_backup_goes_on(copying):
    text = copying.buckets.read_text()
    copying.buckets.write_text(text[: text.index("\n[landlord]")])
    assert copying.running.ask("/v1/backup", backup_body())[0] == 200


def test_rule_32_with_no_backups_set_the_health_says_no_backup(landlord):
    assert _said_of_the_state(landlord)[1] == "no backup"
