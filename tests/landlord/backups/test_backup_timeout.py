"""The instance's backup caller waits longer than the landlord's backup can take: its wait for the
backup before it, the code's most for one dump, and the upload's limit together. The instance can't
import the landlord's area, so this test holds the two apart sides together."""

from sds.identity_and_secrets.landlord_backup import BACKUP_TIMEOUT
from sds.landlord.backup_settings import MOST_DUMP_SECONDS
from sds.landlord.backup_turns import WAIT_SECONDS
from sds.landlord.r2 import PUT_TIMEOUT, TIMEOUT


def test_the_callers_timeout_is_above_the_wait_the_dump_the_upload_and_retentions_list():
    assert BACKUP_TIMEOUT > WAIT_SECONDS + MOST_DUMP_SECONDS + PUT_TIMEOUT + TIMEOUT
