"""The backup's caller: one POST of the name and the ask id, and the landlord's backup or refusal
read from its reply."""

from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.landlord_backup import (
    BACKUP_PATH,
    Backup,
    BackupAnswer,
    key_time,
    object_key,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.backup.conftest import (
    ASK_ID,
    BEGAN,
    DATABASE,
    SHA256,
    backed_up,
)
from tests.identity_and_secrets.landlord.conftest import CredentialAnswer, reply


def test_a_backup_gives_its_time_size_checksum_and_key(backups, landlord):
    landlord.answer(reply(200, backed_up()))
    answer = backups.back_up(DATABASE, ASK_ID)
    assert answer.answer is Backup.BACKED_UP
    assert answer.backup is not None
    assert (answer.backup.time, answer.backup.size, answer.backup.sha256) == (BEGAN, 2048, SHA256)
    assert answer.backup.key == f"{DATABASE}/20261215T200000Z.{ASK_ID}.dump"
    [sent] = landlord.sent
    assert (sent.method, sent.path, sent.json) == (
        "POST",
        BACKUP_PATH,
        {"resource": DATABASE, "ask_id": ASK_ID},
    )


@pytest.mark.parametrize("refusal", ["not_on_the_list", "not_postgres", "too_large"])
def test_each_of_the_backups_refusals_is_refused(backups, landlord, refusal):
    landlord.answer(reply(403, {"refused": refusal}))
    answer = backups.back_up(DATABASE, ASK_ID)
    assert (answer.answer, answer.refusal) == (Backup.REFUSED, Refusal(refusal))


def test_a_name_of_another_shape_is_refused_and_nothing_is_sent(backups, landlord):
    answer = backups.back_up("Not A Name", ASK_ID)
    assert (answer.answer, answer.refusal) == (Backup.REFUSED, Refusal.NOT_A_NAME)
    assert landlord.sent == []


@pytest.mark.parametrize("ask_id", ["", "Not An Id", 7, None])
def test_an_ask_id_of_another_shape_is_the_callers_mistake(backups, landlord, ask_id):
    with pytest.raises(ValueError):
        backups.back_up(DATABASE, ask_id)
    assert landlord.sent == []


def test_a_credential_not_placed_is_couldnt_check_and_nothing_is_sent(backups, landlord, placed):
    placed.answer = CredentialAnswer(Read.NOT_THERE)
    assert backups.back_up(DATABASE, ASK_ID).answer is Backup.COULDNT_CHECK
    assert landlord.sent == []


def test_asking_again_sends_the_same_ask_id(backups, landlord):
    landlord.answer(reply(200, backed_up()), reply(200, backed_up()))
    assert backups.back_up(DATABASE, ASK_ID) == backups.back_up(DATABASE, ASK_ID)
    assert [sent.json for sent in landlord.sent] == [{"resource": DATABASE, "ask_id": ASK_ID}] * 2


def test_an_answer_can_only_be_compared_with_is():
    answer = BackupAnswer(Backup.COULDNT_CHECK, reason="made up")
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


def test_a_keys_time_is_read_back_only_from_a_backups_key():
    at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert key_time(DATABASE, object_key(DATABASE, at, ASK_ID)) == at
    assert key_time("client-a-data", object_key(DATABASE, at, ASK_ID)) is None
    assert key_time(DATABASE, f"{DATABASE}/20261399T000000Z.{ASK_ID}.dump") is None
    assert key_time(DATABASE, f"{DATABASE}/20260102T030405Z.Not-An-Id.dump") is None
