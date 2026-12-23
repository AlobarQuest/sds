"""Rule 12, the state copy's part: the landlord's own copy has a bucket and a credential of its own.
One shared with a client is refused by the rule two clients have, and nothing wrong with the
landlord's table stops a client's backup."""

import pytest

from sds.landlord.backup_settings import read_buckets, read_landlords_bucket
from sds.landlord.clients import ListError
from tests.landlord.backups.conftest import backup_body
from tests.landlord.state_backup.conftest import BUCKET, landlords_table


def _replaced(copying, table):
    text = copying.buckets.read_text()
    copying.buckets.write_text(text[: text.index("\n[landlord]")] + table)


def _bad_tables(copying):
    return {
        "a client's bucket": landlords_table(copying.folder / "r2-landlord", "sds-client-a"),
        "a client's credential": landlords_table(copying.folder / "r2-client-a"),
        "another key": landlords_table("/made-up") + 'region = "made-up"\n',
        "no credential": f'\n[landlord]\nbucket = "{BUCKET}"\n',
        "a relative credential": landlords_table("r2-landlord"),
    }


BAD = (
    "a client's bucket",
    "a client's credential",
    "another key",
    "no credential",
    "a relative credential",
)


@pytest.mark.parametrize("bad", BAD)
def test_rule_12_a_bad_table_of_the_landlords_is_refused_and_clients_are_still_backed_up(
    copying, bad
):
    _replaced(copying, _bad_tables(copying)[bad])
    with pytest.raises(ListError):
        read_landlords_bucket(copying.buckets)
    with pytest.raises(ListError):
        copying.copies.copy_when_due()
    assert copying.storage.calls == []
    assert set(read_buckets(copying.buckets)) == {"client-a", "client-b"}
    assert copying.running.ask("/v1/backup", backup_body())[0] == 200


def test_rule_12_the_copy_goes_to_the_landlords_bucket_alone_with_its_own_credential(copying):
    copying.copied()
    used = {(bucket, key_id) for _, bucket, key_id, _ in copying.storage.calls}
    assert used == {(BUCKET, copying.credential.split(":")[0])}
