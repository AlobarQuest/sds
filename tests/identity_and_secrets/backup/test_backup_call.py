"""The landlord's backup of one database as a module call: the ask, the reply, and the reply's
strict read (rule 30), and the one ask id for each database a work backs up (rule 21)."""

import json
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets import backup_call, restart_call
from sds.identity_and_secrets.landlord_backup import (
    BackedUp,
    Backup,
    BackupAnswer,
    couldnt_back_up,
    object_key,
)
from sds.identity_and_secrets.landlord_replies import Refusal, is_a_name
from sds.orchestrator.work_name import work_name

DATABASE = "member-a-db"
ID = 'reported fact: ["client-a", "member-a", "backup due at 2026-12-17T02:00:00+00:00"]'
STARTED = datetime(2026, 12, 17, 2, 0, tzinfo=UTC)
WORK = work_name(ID, STARTED)
ASK_ID = backup_call.ask_id_of(WORK, DATABASE)
TIME = datetime(2026, 12, 17, 2, 1, tzinfo=UTC)
BACKED_UP = BackedUp(DATABASE, TIME, 4096, "ab" * 32, object_key(DATABASE, TIME, ASK_ID))


def test_a_databases_ask_id_is_a_landlord_name_and_the_same_for_the_work_and_database():
    assert is_a_name(ASK_ID)
    assert backup_call.ask_id_of(WORK, DATABASE) == ASK_ID
    assert backup_call.ask_id_of(work_name(ID + " again", STARTED), DATABASE) != ASK_ID
    assert backup_call.ask_id_of(WORK, "member-a-cache") != ASK_ID


def test_a_work_recreated_under_the_same_id_asks_with_another_ask_id():
    recreated = work_name(ID, datetime(2026, 12, 18, 9, 30, tzinfo=UTC))
    assert backup_call.ask_id_of(recreated, DATABASE) != ASK_ID


def test_the_ask_is_read_back_as_it_was_written_and_isnt_a_restarts():
    text = backup_call.ask(DATABASE, ASK_ID)
    assert backup_call.asked(text) == (DATABASE, ASK_ID)
    assert backup_call.ASK_KEYS != restart_call.ASK_KEYS
    with pytest.raises(ValueError):
        restart_call.asked(text)


@pytest.mark.parametrize(
    "text",
    ['{"database": "member-a-db"}', '{"database": "Not A Name", "ask_id": "a"}', "[]", "zz"],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        backup_call.asked(text)


@pytest.mark.parametrize(
    "answer",
    [
        BackupAnswer(Backup.BACKED_UP, backup=BACKED_UP),
        BackupAnswer(Backup.REFUSED, refusal=Refusal.NOT_POSTGRES),
    ],
)
def test_a_reply_is_read_back_as_its_answer(answer):
    text = backup_call.reply(DATABASE, ASK_ID, answer)
    assert backup_call.read_reply(text, DATABASE, ASK_ID) == answer


def test_couldnt_check_crosses_the_call_without_its_reason():
    text = backup_call.reply(DATABASE, ASK_ID, couldnt_back_up("zz-landlord-said"))

    assert "zz-landlord-said" not in text
    read = backup_call.read_reply(text, DATABASE, ASK_ID)
    assert (read.answer, read.reason) == (Backup.COULDNT_CHECK, backup_call.COULDNT_BACK_UP)


def _written(**changes):
    body = json.loads(
        backup_call.reply(DATABASE, ASK_ID, BackupAnswer(Backup.BACKED_UP, backup=BACKED_UP))
    )
    body |= changes
    return json.dumps({key: value for key, value in body.items() if value is not None})


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("zz-not-json", backup_call.NOT_AN_OBJECT),
        (_written(answer="dumped"), backup_call.NOT_AN_ANSWER),
        (_written(extra="zz"), backup_call.NOT_ITS_KEYS),
        (_written(size=None), backup_call.NOT_ITS_KEYS),
        (_written(database="another-db"), backup_call.NOT_ASKED),
        (_written(ask_id="backup-other"), backup_call.NOT_ASKED),
        (_written(size=0), backup_call.NOT_A_BACKUP),
        (_written(sha256="zz"), backup_call.NOT_A_BACKUP),
        (_written(key="another-db/20261217T020100Z.x.dump"), backup_call.NOT_A_BACKUP),
        (
            json.dumps(
                {"database": DATABASE, "ask_id": ASK_ID, "answer": "refused", "refused": "zz"}
            ),
            backup_call.NOT_A_REFUSAL,
        ),
    ],
)
def test_a_reply_that_isnt_the_calls_is_couldnt_check_in_fixed_words(text, reason):
    read = backup_call.read_reply(text, DATABASE, ASK_ID)
    assert (read.answer, read.reason) == (Backup.COULDNT_CHECK, reason)
    assert "zz" not in read.reason


def test_a_backup_of_another_database_isnt_written():
    other = BackedUp("another-db", TIME, 1, "ab" * 32, object_key("another-db", TIME, ASK_ID))
    with pytest.raises(ValueError):
        backup_call.reply(DATABASE, ASK_ID, BackupAnswer(Backup.BACKED_UP, backup=other))
