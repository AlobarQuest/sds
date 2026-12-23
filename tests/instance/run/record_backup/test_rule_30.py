"""Rule 30, for the record's backup: the landlord's reply is checked before a night counts as good.
One about another database or ask, or with a wrong size or checksum, enters nothing."""

import json

import pytest

from sds.identity_and_secrets.landlord_backup import BackupCaller, object_key
from sds.identity_and_secrets.landlord_replies import Asker
from sds.instance.record_backup_lane import Night, night_ask_id, record_resource
from tests.identity_and_secrets.landlord.conftest import HOST, Placed, reply, to_the_landlord
from tests.instance.run.record_backup.conftest import CLIENT, NIGHT

RESOURCE = record_resource(CLIENT)
ASK_ID = night_ask_id(CLIENT, NIGHT)
GOOD = {
    "resource": RESOURCE,
    "ask_id": ASK_ID,
    "time": NIGHT.isoformat(),
    "size": 2048,
    "sha256": "ab" * 32,
    "key": object_key(RESOURCE, NIGHT, ASK_ID),
}


@pytest.fixture
def asks(a_lane, landlord):
    asker = Asker(HOST, Placed(), to_the_landlord(landlord), timeout=5.0)
    return a_lane(back_up=BackupCaller(asker).back_up)


def test_rule_30_a_reply_of_the_contract_is_entered(asks, landlord, clock, nights):
    landlord.answer(reply(200, GOOD))
    assert [report.night for report in asks.report(clock())] == [Night.GOOD]
    assert json.loads(landlord.sent[0].body) == {"resource": RESOURCE, "ask_id": ASK_ID}
    assert nights() == [NIGHT]


@pytest.mark.parametrize(
    "wrong",
    [
        {"resource": "another-record"},
        {"ask_id": "another-ask"},
        {"size": 0},
        {"sha256": "zz"},
        {"time": "last night"},
        {"key": "another-key"},
        {"more": "zz"},
    ],
    ids=lambda wrong: next(iter(wrong)),
)
def test_rule_30_a_reply_that_isnt_of_the_contract_enters_nothing(
    asks, landlord, clock, nights, wrong
):
    landlord.answer(reply(200, GOOD | wrong))
    assert Night.COULDNT_CHECK in [report.night for report in asks.report(clock())]
    assert nights() == []
