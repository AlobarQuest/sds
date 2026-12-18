"""The secret store station takes a backup's call through the backup caller the wiring joins, names
the member as acted on only when the database was backed up (rule 25), and refuses a backup's call
with no caller joined, or one that names nothing it may act on, before anything is asked."""

from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets import backup_call
from sds.identity_and_secrets.landlord_backup import BackedUp, Backup, BackupAnswer, object_key
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.secret_store.station import NAMES_NOTHING, NO_BACKUPS, SecretStoreStation
from tests.modules.secret_store.conftest import ACTOR, MEMBER, NOW, WORK_NAME, secret_store_call

DATABASE = "member-a-db"
ASK_ID = backup_call.ask_id_of(WORK_NAME, DATABASE)
TIME = datetime(2026, 12, 17, 2, tzinfo=UTC)
BACKED_UP = BackedUp(DATABASE, TIME, 10, "cd" * 32, object_key(DATABASE, TIME, ASK_ID))


class Backups:
    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def back_up(self, resource, ask_id):
        self.asked.append((resource, ask_id))
        return self.answer


def station_with(caller, backups):
    return SecretStoreStation(ACTOR, caller, clock=lambda: NOW, backups=backups)


def test_a_backed_up_database_names_the_member_it_acted_on_and_the_backup(caller):
    backups = Backups(BackupAnswer(Backup.BACKED_UP, backup=BACKED_UP))

    reply = station_with(caller, backups).call(secret_store_call(backup_call.ask(DATABASE, ASK_ID)))

    assert backups.asked == [(DATABASE, ASK_ID)]
    assert reply.acted_on == (MEMBER,)
    assert backup_call.read_reply(reply.data, DATABASE, ASK_ID).backup == BACKED_UP


def test_a_refused_backup_acted_on_nothing_and_says_the_refusal(caller):
    backups = Backups(BackupAnswer(Backup.REFUSED, refusal=Refusal.NOT_ON_THE_LIST))

    reply = station_with(caller, backups).call(secret_store_call(backup_call.ask(DATABASE, ASK_ID)))

    assert reply.acted_on == ()
    assert backup_call.read_reply(reply.data, DATABASE, ASK_ID).refusal is Refusal.NOT_ON_THE_LIST


@pytest.mark.parametrize(
    ("backups", "may_act_on", "message"),
    [(None, (MEMBER,), NO_BACKUPS), ("joined", (), NAMES_NOTHING)],
    ids=["no caller joined", "names nothing"],
)
def test_a_backup_that_cant_be_asked_is_refused_before_anything_is_asked(
    caller, backups, may_act_on, message
):
    joined = Backups(BackupAnswer(Backup.BACKED_UP, backup=BACKED_UP))
    station = station_with(caller, joined if backups else None)

    with pytest.raises(ValueError, match=message):
        station.call(secret_store_call(backup_call.ask(DATABASE, ASK_ID), may_act_on=may_act_on))

    assert joined.asked == []
