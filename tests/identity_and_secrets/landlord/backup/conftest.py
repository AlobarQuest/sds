"""The backup's caller, over the stand-in landlord, which answers each ask with the reply a test
gives it. Nothing here is real."""

from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.landlord_backup import BackupCaller, object_key
from sds.identity_and_secrets.landlord_replies import Asker
from tests.identity_and_secrets.landlord.conftest import HOST, TIMEOUT

DATABASE = "client-a-database"
ASK_ID = "0b6f2c1e-made-up-backup"
BEGAN = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
SHA256 = "ab" * 32


def backed_up(**changed):
    """The landlord's reply to a backup of `DATABASE` for `ASK_ID`, with `changed` in place."""
    return {
        "resource": DATABASE,
        "ask_id": ASK_ID,
        "time": BEGAN.isoformat(),
        "size": 2048,
        "sha256": SHA256,
        "key": object_key(DATABASE, BEGAN, ASK_ID),
    } | changed


@pytest.fixture
def backups(placed, landlord_outbound):
    return BackupCaller(Asker(HOST, placed, landlord_outbound, timeout=TIMEOUT))
