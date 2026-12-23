"""Rule 23, for the record's backup: the landlord credential goes to the ask's header alone, and no
entry, log line, or alert holds it, whatever the landlord says."""

import pytest
from structlog.testing import capture_logs

from sds.identity_and_secrets.landlord_backup import BackupCaller
from sds.identity_and_secrets.landlord_replies import Asker
from sds.instance.runner import Runner
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    HOST,
    Placed,
    reply,
    to_the_landlord,
)
from tests.instance.run.conftest import unwrapped


@pytest.mark.parametrize("raises", [False, True], ids=["replies with it", "raises with it"])
def test_rule_23_the_credential_is_in_no_entry_log_or_alert(
    alone, clock, landlord, record, hub, raises
):
    landlord.answer(reply(500, {"error": CREDENTIAL}))
    landlord.raises = OSError(CREDENTIAL) if raises else None
    [lane] = alone.reporters
    asker = Asker(HOST, Placed(), to_the_landlord(landlord), timeout=5.0)
    unwrapped(lane).back_up = BackupCaller(asker).back_up

    with capture_logs() as logs:
        Runner(alone, clock).one_pass()

    assert landlord.sent and hub.sent
    assert all(CREDENTIAL not in each.url + str(each.body) for each in landlord.sent)
    assert CREDENTIAL not in repr(record.kept) + repr(logs) + repr(hub.sent)
