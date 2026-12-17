"""Rule 30, the backup's part: the landlord's reply is checked whole before it's used. Anything not
of the contract is couldn't check, and the landlord's text never reaches a reason."""

import pytest

from sds.identity_and_secrets.landlord_backup import Backup
from sds.identity_and_secrets.outbound import NoAnswer
from tests.identity_and_secrets.landlord.backup.conftest import ASK_ID, DATABASE, backed_up
from tests.identity_and_secrets.landlord.conftest import reply

MARKER = "zz-backup-marker"


@pytest.mark.parametrize(
    "status, body",
    [
        (200, backed_up(resource="another-database")),
        (200, backed_up(ask_id="another-ask")),
        (200, backed_up(extra=MARKER)),
        (200, {"resource": DATABASE, "ask_id": ASK_ID}),
        (200, backed_up(time="yesterday " + MARKER)),
        (200, backed_up(time="2026-12-15T20:00:00")),
        (200, backed_up(size=0)),
        (200, backed_up(size=True)),
        (200, backed_up(size="2048")),
        (200, backed_up(sha256="AB" * 32)),
        (200, backed_up(sha256=MARKER)),
        (200, backed_up(key=f"another-database/20261215T200000Z.{ASK_ID}.dump")),
        (200, backed_up(key=f"{DATABASE}/20261215T210000Z.{ASK_ID}.dump")),
        (200, [MARKER]),
        (200, b"not json " + MARKER.encode()),
        (202, backed_up()),
        (403, {"refused": MARKER}),
        (403, {"refused": "over_share"}),
        (403, {"refused": "not_a_name"}),
        (403, {"refused": "too_large", "extra": MARKER}),
        (500, {"error": MARKER}),
    ],
)
def test_rule_30_a_backup_reply_not_of_the_contract_is_couldnt_check(
    backups, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = backups.back_up(DATABASE, ASK_ID)
    assert answer.answer is Backup.COULDNT_CHECK
    assert (answer.backup, answer.refusal) == (None, None)
    assert MARKER not in answer.reason


def test_rule_30_no_answer_is_couldnt_check(backups, landlord):
    landlord.raises = NoAnswer("the request got no answer: TimeoutError")
    assert backups.back_up(DATABASE, ASK_ID).answer is Backup.COULDNT_CHECK
